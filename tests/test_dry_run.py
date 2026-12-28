import pytest

from .conftest import call, info, reply

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("args", [{}, {"dry_run": True}])
@pytest.mark.parametrize("tool", ["restart_zigbee", "reboot_device"])
async def test_dry_run_sends_no_command(fake, tool, args):
    result = await call({"main": fake.host}, tool, {"device": "main", **args})
    answer = result.structured_content
    assert answer["device"] == "main"
    assert answer["role"] == "coordinator"
    assert answer["dry_run"] is True
    assert "whole Zigbee network is down" in answer["effect"]
    assert "result" not in answer
    assert fake.commands == []
    assert [path for path, _, _ in fake.requests] == ["/ha_info"]


@pytest.mark.parametrize("tool", ["restart_zigbee", "reboot_device"])
async def test_dry_run_names_the_router_role(fake, tool):
    fake.answers["/ha_info"] = reply(info(1))
    result = await call({"attic": fake.host}, tool, {"device": "attic"})
    answer = result.structured_content
    assert answer["role"] == "router"
    assert "it is a router" in answer["effect"]
    assert fake.commands == []
