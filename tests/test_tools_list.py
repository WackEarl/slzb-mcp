import sys

import pytest
from mcp import Client, StdioServerParameters

pytestmark = pytest.mark.anyio


async def test_tools_list_over_stdio():
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "slzb_mcp"],
        env={"SLZB_DEVICES": "coordinator=192.0.2.10"},
    )
    async with Client(server, read_timeout_seconds=30) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        listed = await client.call_tool("list_devices", {})
    assert sorted(tools) == [
        "device_info",
        "device_status",
        "health_summary",
        "list_devices",
        "reboot_device",
        "restart_zigbee",
    ]
    writes = {"restart_zigbee", "reboot_device"}
    for name, tool in tools.items():
        assert tool.annotations.read_only_hint is (name not in writes)
        if name in writes:
            assert tool.annotations.destructive_hint is True
            assert tool.input_schema["properties"]["dry_run"]["default"] is True
    assert listed.structured_content == {
        "devices": [{"device": "coordinator", "host": "192.0.2.10"}]
    }
