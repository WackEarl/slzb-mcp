import logging

import pytest

from .conftest import PASSWORD, call, drop, hang, reply, text_of

pytestmark = pytest.mark.anyio

LOGIN = {"user": "admin", "password": PASSWORD}
UNEXPECTED = "main: unexpected answer from the device"
TIMEOUT = "main: timeout, no answer within 1 s"
LOST = "main: not reachable, connection failed or was lost"
REJECTED = "main: login rejected, check SLZB_USER and SLZB_PASSWORD"


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (reply("", 401), REJECTED),
        (reply("", 404), UNEXPECTED),
        (reply("", 500), UNEXPECTED),
        (reply("{broken"), UNEXPECTED),
        (reply({"Other": {}}), UNEXPECTED),
        (reply([]), UNEXPECTED),
        (hang, TIMEOUT),
        (drop, LOST),
    ],
    ids=["401", "404", "500", "json", "fields", "list", "timeout", "drop"],
)
@pytest.mark.parametrize(
    ("tool", "path"), [("device_info", "/ha_info"), ("device_status", "/ha_sensors")]
)
async def test_errors_are_short(fake, caplog, capfd, tool, path, answer, message):
    caplog.set_level(logging.DEBUG)
    fake.answers[path] = answer
    # pysmlight falls back to the dashboard page when /ha_info is missing.
    fake.answers["/api2"] = reply("", 404)
    result = await call({"main": fake.host}, tool, {"device": "main"}, timeout=1, **LOGIN)
    assert result.is_error
    assert text_of(result) == f"Error executing tool {tool}: {message}"
    output = caplog.text + "".join(capfd.readouterr())
    assert PASSWORD not in output
    assert "Traceback" not in output


async def test_errors_missing_login(fake):
    fake.answers["/ha_info"] = reply("", 401)
    result = await call({"main": fake.host}, "device_info", {"device": "main"})
    assert result.is_error
    assert "main: login required, set SLZB_USER" in text_of(result)


@pytest.mark.parametrize(
    "tool", ["device_info", "device_status", "restart_zigbee", "reboot_device"]
)
async def test_errors_unknown_device(fake, tool):
    devices = {"main": fake.host, "attic": "192.0.2.11"}
    result = await call(devices, tool, {"device": "192.0.2.99"}, **LOGIN)
    assert result.is_error
    assert "unknown device, configured are: main, attic" in text_of(result)
    assert PASSWORD not in text_of(result)
    assert fake.requests == []
