"""A fake SLZB device on 127.0.0.1. Tests never talk to real devices."""

import asyncio
import socket
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import pytest
from aiohttp import web
from mcp import Client

from slzb_mcp.config import Config
from slzb_mcp.server import build_server

PASSWORD = "s3cret-pass"

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


def info(zb_type: int = 0, **changes: Any) -> dict[str, Any]:
    return {
        "Info": {
            "coord_mode": 0,
            "device_ip": "192.0.2.10",
            "fw_channel": "release",
            "hostname": "slzb-coordinator",
            "hw_version": "100",
            "model": "SLZB-06MG26",
            "sw_version": "v3.1.0",
            "radios": [{"chip_index": 0, "zb_type": zb_type, "zb_version": 20250220}],
            **changes,
        }
    }


SENSORS = {
    "Sensors": {
        "esp32_temp": 41.5,
        "zb_temp": 36.25,
        "uptime": 3600,
        "socket_uptime": 1800,
        "ram_usage": 120,
        "fs_used": 200,
        "ethernet": True,
        "wifi_connected": False,
        "vpn_status": False,
    }
}


def reply(body: Any, status: int = 200) -> Handler:
    async def handler(request: web.Request) -> web.StreamResponse:
        if isinstance(body, str):
            return web.Response(text=body, status=status)
        return web.json_response(body, status=status)

    return handler


async def drop(request: web.Request) -> web.StreamResponse:
    """Close the connection without an answer, as a rebooting device does."""
    assert request.transport is not None
    request.transport.close()
    return web.Response()


async def hang(request: web.Request) -> web.StreamResponse:
    await asyncio.sleep(30)
    return web.Response()


class FakeDevice:
    def __init__(self) -> None:
        self.requests: list[tuple[str, dict[str, str], str | None]] = []
        self.answers: dict[str, Handler] = {
            "/ha_info": reply(info()),
            "/ha_sensors": reply(SENSORS),
            "/api2": reply("ok"),
        }
        self.host = ""

    async def handle(self, request: web.Request) -> web.StreamResponse:
        self.requests.append(
            (request.path, dict(request.query), request.headers.get("Authorization"))
        )
        return await self.answers.get(request.path, reply("", 404))(request)

    @property
    def commands(self) -> list[dict[str, str]]:
        return [query for _, query, _ in self.requests if query.get("action") == "4"]


@asynccontextmanager
async def running(device: FakeDevice):
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", device.handle)
    runner = web.AppRunner(app, shutdown_timeout=0.1)
    await runner.setup()
    try:
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        device.host = f"127.0.0.1:{runner.addresses[0][1]}"
        yield device
    finally:
        await runner.cleanup()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def fake():
    async with running(FakeDevice()) as device:
        yield device


def text_of(result: Any) -> str:
    return "\n".join(block.text for block in result.content)


async def call(devices: dict[str, str], tool: str, args: dict | None = None, **config):
    """Call one tool through a real MCP client and server."""
    server = build_server(Config(devices=devices, **config))
    async with Client(server) as client:
        return await client.call_tool(tool, args or {})


@pytest.fixture
def unused_tcp_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]
