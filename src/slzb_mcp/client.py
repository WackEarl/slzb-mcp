"""Access to SLZB devices through pysmlight, with timeouts and short errors."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import aiohttp
from pysmlight.const import MODE_LIST, ZB_TYPES, Commands
from pysmlight.exceptions import SmlightAuthError, SmlightConnectionError
from pysmlight.models import Info, Radio, Sensors
from pysmlight.web import Api2

from slzb_mcp.config import Config

logger = logging.getLogger(__name__)

# pysmlight parses without checks, so a missing page, broken JSON or a changed
# field surfaces as one of these.
UNEXPECTED_ANSWER = (
    aiohttp.ClientError,
    AttributeError,
    LookupError,
    TypeError,
    ValueError,
)


class DeviceError(Exception):
    """Expected failure with a message that is safe to show to the model."""


class RedirectError(aiohttp.ClientError):
    """The device answered with a redirect, which is never followed."""


async def single_attempt(
    request: aiohttp.ClientRequest,
    handler: Callable[[aiohttp.ClientRequest], Awaitable[aiohttp.ClientResponse]],
) -> aiohttp.ClientResponse:
    """Send each request exactly once.

    aiohttp repeats a GET when the connection drops before the answer, and
    pysmlight sends commands as GET, so a restart could be sent twice. aiohttp
    only repeats on the two exception types caught here; their common base class
    is not repeated, and pysmlight still reports it as a connection error.
    """
    try:
        response = await handler(request)
    except aiohttp.ClientConnectorError:
        raise
    except (aiohttp.ClientOSError, aiohttp.ServerDisconnectedError) as err:
        raise aiohttp.ClientConnectionError("Connection lost") from err
    if response.status in (301, 302, 303, 307, 308):
        response.close()
        raise RedirectError("Redirect refused")
    return response


class Connection:
    """One short-lived session with one device."""

    api: Api2

    def __init__(self) -> None:
        self.request_sent = False

    async def mark_sent(self, *_: Any) -> None:
        self.request_sent = True

    async def info(self) -> Info:
        return await self.api.get_info()

    async def sensors(self) -> Sensors:
        return await self.api.get_sensors()

    async def command(self, command: Commands, radio: int | None = None) -> str:
        """Send a command once; return `confirmed` or `sent_unconfirmed`."""
        extra = None if radio is None else f"idx:{radio}"
        self.request_sent = False
        try:
            accepted = await self.api.set_cmd(command, extra)
        except (SmlightConnectionError, aiohttp.ClientPayloadError, TimeoutError):
            if self.request_sent:
                return "sent_unconfirmed"
            raise
        if not accepted:
            raise DeviceError("the device answered but did not accept the command")
        return "confirmed"


class SlzbClient:
    def __init__(self, config: Config) -> None:
        self.config = config

    def host(self, device: str) -> str:
        try:
            return self.config.devices[device]
        except KeyError:
            names = ", ".join(self.config.devices)
            raise DeviceError(f"unknown device, configured are: {names}") from None

    @asynccontextmanager
    async def connect(self, device: str) -> AsyncIterator[Connection]:
        """Open a session and turn every failure into a DeviceError."""
        host = self.host(device)
        connection = Connection()
        trace = aiohttp.TraceConfig()
        trace.on_request_headers_sent.append(connection.mark_sent)
        try:
            async with aiohttp.ClientSession(
                connector=aiohttp.TCPConnector(force_close=True),
                timeout=aiohttp.ClientTimeout(total=self.config.timeout),
                middlewares=(single_attempt,),
                trace_configs=[trace],
            ) as session:
                connection.api = Api2(host, session=session)
                if self.config.user is not None and self.config.password is not None:
                    connection.api.auth = aiohttp.encode_basic_auth(
                        self.config.user, self.config.password
                    )
                yield connection
        except DeviceError as err:
            raise DeviceError(f"{device}: {err}") from None
        except SmlightAuthError:
            reason = (
                "login required, set SLZB_USER and SLZB_PASSWORD"
                if self.config.user is None
                else "login rejected, check SLZB_USER and SLZB_PASSWORD"
            )
            raise DeviceError(f"{device}: {reason}") from None
        except TimeoutError:
            raise DeviceError(
                f"{device}: timeout, no answer within {self.config.timeout:g} s"
            ) from None
        except SmlightConnectionError:
            raise DeviceError(
                f"{device}: not reachable, connection failed or was lost"
            ) from None
        except UNEXPECTED_ANSWER as err:
            # Only the type is logged, the text may quote device data.
            logger.warning("%s: unexpected answer (%s)", device, type(err).__name__)
            raise DeviceError(f"{device}: unexpected answer from the device") from None

    async def device_info(self, device: str) -> dict[str, Any]:
        async with self.connect(device) as connection:
            return {"device": device, **info_fields(await connection.info())}

    async def device_status(self, device: str) -> dict[str, Any]:
        async with self.connect(device) as connection:
            return {"device": device, **status_fields(await connection.sensors())}


def radio_type(radio: Radio) -> str:
    if radio.zb_type is None:
        return "unknown"
    return ZB_TYPES.get(radio.zb_type, "unknown")


def info_fields(info: Info) -> dict[str, Any]:
    mode = None
    if info.coord_mode is not None:
        mode = MODE_LIST.get(info.coord_mode, "unknown")
    return {
        "model": info.model,
        "hostname": info.hostname,
        "ip": info.device_ip,
        "hardware_version": info.hw_version,
        "core_version": info.sw_version,
        "firmware_channel": info.fw_channel,
        "connection_mode": mode,
        "radios": [
            {
                "index": radio.chip_index,
                "type": radio_type(radio),
                "zigbee_version": radio.zb_version,
            }
            for radio in info.radios
        ],
    }


def status_fields(sensors: Sensors) -> dict[str, Any]:
    """Sensor values under their pysmlight names, not converted."""
    return {
        name: getattr(sensors, name)
        for name in (
            "esp32_temp",
            "zb_temp",
            "zb_temp2",
            "uptime",
            "socket_uptime",
            "socket_uptime2",
            "socket_uptime3",
            "ram_usage",
            "psram_usage",
            "fs_used",
            "ethernet",
            "wifi_connected",
            "wifi_status",
            "vpn_enabled",
            "vpn_status",
        )
    }
