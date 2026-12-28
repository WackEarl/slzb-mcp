"""MCP tools for SMLIGHT SLZB devices."""

from __future__ import annotations

import asyncio
import os
import sys
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pysmlight.const import Commands

from slzb_mcp import __version__
from slzb_mcp.client import DeviceError, SlzbClient, radio_type
from slzb_mcp.config import Config, ConfigError, load_config

READ = ToolAnnotations(read_only_hint=True)
WRITE = ToolAnnotations(
    read_only_hint=False, destructive_hint=True, idempotent_hint=False
)

NETWORK_DOWN = "the whole Zigbee network is down for a short time"
ROUTER_DOWN = "Zigbee devices routed through it lose their connection for a short time"


def effect_of(action: str, roles: list[str]) -> str:
    if "coordinator" in roles:
        return f"{action}; it is the coordinator, so {NETWORK_DOWN}"
    if roles and all(role == "router" for role in roles):
        return f"{action}; it is a router, {ROUTER_DOWN}"
    return f"{action}; if it is the coordinator, {NETWORK_DOWN}"


def outcome(result: str) -> dict[str, str]:
    if result == "sent_unconfirmed":
        return {
            "result": result,
            "note": "the command was sent, but the connection ended without an "
            "answer; it was not repeated. Check device_status before trying again",
        }
    return {"result": result}


def build_server(config: Config) -> MCPServer:
    client = SlzbClient(config)
    mcp = MCPServer(
        name="slzb-mcp",
        version=__version__,
        instructions=(
            "Status of SMLIGHT SLZB Zigbee devices on the local network, and "
            "restarts of the Zigbee radio or the whole device. Call list_devices "
            "for the device names. Restarts only preview unless dry_run=false."
        ),
    )

    @mcp.tool(annotations=READ)
    async def list_devices() -> dict[str, Any]:
        """List the configured device names and hosts, without network access."""
        return {
            "devices": [
                {"device": name, "host": host} for name, host in config.devices.items()
            ]
        }

    @mcp.tool(annotations=READ)
    async def device_info(device: str) -> dict[str, Any]:
        """Model, hostname, IP, versions, connection mode and radios of a device.

        device is a name from list_devices.
        """
        try:
            return await client.device_info(device)
        except DeviceError as err:
            raise ToolError(str(err)) from None

    @mcp.tool(annotations=READ)
    async def device_status(device: str) -> dict[str, Any]:
        """Temperatures, uptimes, memory, file system and link state of a device.

        device is a name from list_devices. Values are as reported by the
        firmware; null means not reported.
        """
        try:
            return await client.device_status(device)
        except DeviceError as err:
            raise ToolError(str(err)) from None

    @mcp.tool(annotations=READ)
    async def health_summary() -> dict[str, Any]:
        """Info and status of all devices; a failing device gets an error entry."""

        async def check(device: str) -> dict[str, Any]:
            entry: dict[str, Any] = {"device": device, "ok": False}
            try:
                entry["info"] = await client.device_info(device)
                entry["status"] = await client.device_status(device)
            except DeviceError as err:
                entry["error"] = str(err)
            else:
                entry["ok"] = True
            return entry

        entries = await asyncio.gather(*(check(name) for name in config.devices))
        return {"ok": all(entry["ok"] for entry in entries), "devices": entries}

    @mcp.tool(annotations=WRITE)
    async def restart_zigbee(
        device: str, radio: int = 0, dry_run: bool = True
    ) -> dict[str, Any]:
        """Restart one Zigbee radio of a device.

        device is a name from list_devices, radio an index from device_info.
        dry_run=true (default) sends no command and describes the effect.
        Restarting the coordinator takes the whole Zigbee network down for a
        short time. Never repeat the call after sent_unconfirmed without
        checking device_status.
        """
        try:
            async with client.connect(device) as connection:
                info = await connection.info()
                radios = {
                    item.chip_index: item
                    for item in info.radios
                    if item.chip_index is not None
                }
                if radio not in radios:
                    known = ", ".join(str(index) for index in radios) or "none"
                    raise DeviceError(f"no radio {radio}, reported are: {known}")
                role = radio_type(radios[radio])
                answer = {
                    "device": device,
                    "model": info.model,
                    "radio": radio,
                    "role": role,
                    "dry_run": dry_run,
                    "effect": effect_of(f"restarts Zigbee radio {radio}", [role]),
                }
                if dry_run:
                    return answer
                result = await connection.command(Commands.CMD_ZB_RST, radio)
                return answer | outcome(result)
        except DeviceError as err:
            raise ToolError(str(err)) from None

    @mcp.tool(annotations=WRITE)
    async def reboot_device(device: str, dry_run: bool = True) -> dict[str, Any]:
        """Reboot a whole device, including its network connection.

        device is a name from list_devices. dry_run=true (default) sends no
        command and describes the effect. Rebooting the coordinator takes the
        whole Zigbee network down for a short time. Never repeat the call after
        sent_unconfirmed without checking device_status.
        """
        try:
            async with client.connect(device) as connection:
                info = await connection.info()
                roles = [radio_type(item) for item in info.radios]
                answer = {
                    "device": device,
                    "model": info.model,
                    "role": ", ".join(roles),
                    "dry_run": dry_run,
                    "effect": effect_of("reboots the whole device", roles),
                }
                if dry_run:
                    return answer
                result = await connection.command(Commands.CMD_ESP_RES)
                return answer | outcome(result)
        except DeviceError as err:
            raise ToolError(str(err)) from None

    return mcp


def main() -> None:
    """Start the stdio MCP server. No device is contacted at startup."""
    try:
        config = load_config(os.environ)
    except ConfigError as err:
        sys.exit(f"slzb-mcp: {err}")
    build_server(config).run()
