import base64

import pytest

from .conftest import PASSWORD, call, info, reply, text_of

pytestmark = pytest.mark.anyio


async def test_device_info(fake):
    result = await call({"main": fake.host}, "device_info", {"device": "main"})
    assert result.structured_content == {
        "device": "main",
        "model": "SLZB-06Mg26",
        "hostname": "slzb-coordinator",
        "ip": "192.0.2.10",
        "hardware_version": "1.00",
        "core_version": "v3.1.0",
        "firmware_channel": "release",
        "connection_mode": "eth",
        "radios": [{"index": 0, "type": "coordinator", "zigbee_version": "20250220"}],
    }
    assert [path for path, _, _ in fake.requests] == ["/ha_info"]


@pytest.mark.parametrize(
    ("zb_type", "name"), [(1, "router"), (2, "thread"), (99, "unknown")]
)
async def test_radio_types(fake, zb_type, name):
    fake.answers["/ha_info"] = reply(info(zb_type))
    result = await call({"main": fake.host}, "device_info", {"device": "main"})
    assert result.structured_content["radios"][0]["type"] == name


async def test_device_status(fake):
    result = await call({"main": fake.host}, "device_status", {"device": "main"})
    status = result.structured_content
    assert status["device"] == "main"
    assert status["esp32_temp"] == 41.5
    assert status["uptime"] == 3600
    assert status["socket_uptime"] == 1800
    assert status["ram_usage"] == 120
    assert status["fs_used"] == 200
    assert status["ethernet"] is True
    assert status["wifi_connected"] is False
    assert status["vpn_status"] is False
    assert status["zb_temp2"] is None


async def test_credentials_are_sent(fake):
    await call(
        {"main": fake.host},
        "device_info",
        {"device": "main"},
        user="admin",
        password=PASSWORD,
    )
    token = base64.b64encode(f"admin:{PASSWORD}".encode()).decode()
    assert [auth for _, _, auth in fake.requests] == [f"Basic {token}"]


async def test_health_summary_keeps_working_devices(fake, unused_tcp_port):
    devices = {"main": fake.host, "attic": f"127.0.0.1:{unused_tcp_port}"}
    result = await call(devices, "health_summary")
    assert not result.is_error, text_of(result)
    summary = result.structured_content
    assert summary["ok"] is False
    main, attic = summary["devices"]
    assert main["ok"] is True
    assert main["info"]["model"] == "SLZB-06Mg26"
    assert main["status"]["uptime"] == 3600
    assert attic["device"] == "attic"
    assert attic["ok"] is False
    assert "not reachable" in attic["error"]
