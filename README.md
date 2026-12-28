# slzb-mcp

[![CI](https://github.com/WackEarl/slzb-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/WackEarl/slzb-mcp/actions/workflows/ci.yml)

stdio MCP server for [SMLIGHT](https://smlight.tech/) SLZB Zigbee devices. It
reads their state over the local HTTP API and can restart the Zigbee radio or
the whole device. Based on [pysmlight](https://github.com/smlight-tech/pysmlight).

It does not update firmware, change settings, read logs or contact the SMLIGHT
cloud. The model can only pick configured device names, never an address.

Only devices running SMLIGHT's own firmware, SLZB-OS, are supported. Devices
flashed with other firmware, such as ESPHome, do not offer this HTTP API. Leave
them out of `SLZB_DEVICES`, otherwise `health_summary` reports an error for them
every time.

## Run

```bash
SLZB_DEVICES="coordinator=192.0.2.10,attic=192.0.2.11" \
  uvx --from git+https://github.com/WackEarl/slzb-mcp@v0.1.0 slzb-mcp
```

From a local checkout:

```bash
uvx --from /path/to/slzb-mcp slzb-mcp
```

The process speaks MCP over stdio. No device is contacted at startup.

## Configuration

| Variable | Required | Meaning |
|---|---|---|
| `SLZB_DEVICES` | yes | `name=host[,name=host]`. Names are unique and match `[a-z0-9_-]{1,32}`. A host is a hostname or IPv4 address with an optional port, without scheme or path. |
| `SLZB_USER`, `SLZB_PASSWORD` | no | Login of the web interface. Set both or neither. Used for all devices; run a second server entry for devices with another login. |
| `SLZB_TIMEOUT` | no | Seconds per request, 1 to 60, default 10. |

The devices only offer HTTP, so the login crosses the local network
unencrypted.

## Tools

| Tool | Effect |
|---|---|
| `list_devices()` | Configured names and hosts, without network access. |
| `device_info(device)` | Model, hostname, IP, hardware and core version, firmware channel, connection mode, and index, type and Zigbee version of each radio. The Zigbee version is `null` when the device does not report one. |
| `device_status(device)` | Temperatures, uptimes, memory, file system, Ethernet, Wi-Fi and VPN state. |
| `health_summary()` | Info and status of all devices. A failing device gets an error entry, the others still report. |
| `restart_zigbee(device, radio=0, dry_run=true)` | **Write.** Restarts one Zigbee radio. |
| `reboot_device(device, dry_run=true)` | **Write.** Reboots the whole device. |

Both write tools only preview by default: they read the device info and
describe the effect, but send no command. Restarting the coordinator takes the
whole Zigbee network down for a short time.

With `dry_run=false` the command is sent exactly once. The `result` is
`confirmed` when the device accepted it, or `sent_unconfirmed` when the
connection ended or timed out before the answer. In that case check
`device_status` before trying again.

If your MCP hub can lock tools, lock `restart_zigbee` and `reboot_device` so
that each use needs an approval.

## Development

```bash
uv sync --frozen --extra dev
uv run --extra dev pytest
uvx ruff@0.17.6 check .
```

The tests use a fake HTTP server on 127.0.0.1 and never contact a real device.

## Credits

- [pysmlight](https://github.com/smlight-tech/pysmlight), Apache-2.0, talks to
  the devices.
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), MIT.

This project is not affiliated with SMLIGHT. Licensed under the [MIT License](LICENSE).
