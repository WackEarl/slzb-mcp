import pytest
from aiohttp import web

from .conftest import call, drop, hang, info, reply, text_of

pytestmark = pytest.mark.anyio

CASES = [
    ("restart_zigbee", {"action": "4", "cmd": "1"}),
    ("reboot_device", {"action": "4", "cmd": "3"}),
]
ARGS = {"device": "main", "dry_run": False}


@pytest.mark.parametrize(("tool", "command"), CASES)
async def test_restart_sends_one_command(fake, tool, command):
    result = await call({"main": fake.host}, tool, ARGS)
    assert result.structured_content["result"] == "confirmed"
    assert result.structured_content["dry_run"] is False
    assert fake.commands == [command]


async def cut_body(request: web.Request) -> web.StreamResponse:
    """Announce a longer answer than is sent before the connection closes."""
    response = web.StreamResponse(headers={"Content-Length": "100"})
    await response.prepare(request)
    await response.write(b"o")
    request.transport.close()
    return response


@pytest.mark.parametrize("answer", [drop, cut_body, hang])
@pytest.mark.parametrize(("tool", "command"), CASES)
async def test_restart_is_never_repeated(fake, tool, command, answer):
    fake.answers["/api2"] = answer
    result = await call({"main": fake.host}, tool, ARGS, timeout=1)
    assert not result.is_error, text_of(result)
    assert result.structured_content["result"] == "sent_unconfirmed"
    assert fake.commands == [command]


async def test_restart_second_radio(fake):
    radios = [{"chip_index": 0, "zb_type": 0}, {"chip_index": 1, "zb_type": 2}]
    fake.answers["/ha_info"] = reply(info(radios=radios))
    result = await call({"main": fake.host}, "restart_zigbee", {**ARGS, "radio": 1})
    assert result.structured_content["role"] == "thread"
    assert fake.commands == [{"action": "4", "cmd": "1", "idx": "1"}]


@pytest.mark.parametrize("radio", [1, -1])
async def test_restart_unknown_radio(fake, radio):
    result = await call({"main": fake.host}, "restart_zigbee", {**ARGS, "radio": radio})
    assert result.is_error
    assert f"no radio {radio}, reported are: 0" in text_of(result)
    assert fake.commands == []


@pytest.mark.parametrize("answer", [reply("error"), reply("", 404), reply("", 500)])
async def test_restart_not_accepted(fake, answer):
    fake.answers["/api2"] = answer
    result = await call({"main": fake.host}, "reboot_device", ARGS)
    assert result.is_error
    assert "did not accept the command" in text_of(result)
    assert len(fake.commands) == 1


async def test_restart_does_not_follow_redirects(fake):
    async def redirect(request: web.Request) -> web.StreamResponse:
        raise web.HTTPTemporaryRedirect(request.path_qs)

    fake.answers["/api2"] = redirect
    result = await call({"main": fake.host}, "reboot_device", ARGS)
    assert result.is_error
    assert len(fake.commands) == 1


async def test_restart_unreachable_is_not_reported_as_sent(unused_tcp_port):
    host = f"127.0.0.1:{unused_tcp_port}"
    result = await call({"main": host}, "reboot_device", ARGS)
    assert result.is_error
    assert "not reachable" in text_of(result)
