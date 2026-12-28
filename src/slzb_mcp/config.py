"""Configuration from environment variables."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from ipaddress import IPv4Address

DEFAULT_TIMEOUT = 10.0
MIN_TIMEOUT = 1.0
MAX_TIMEOUT = 60.0

NAME_PATTERN = re.compile(r"[a-z0-9_-]{1,32}")
LABEL_PATTERN = re.compile(r"[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?")


class ConfigError(Exception):
    """Invalid configuration.

    Messages never quote the rejected value: a misplaced URL or variable may
    contain credentials.
    """


@dataclass(frozen=True)
class Config:
    devices: dict[str, str]
    user: str | None = None
    password: str | None = field(default=None, repr=False)
    timeout: float = DEFAULT_TIMEOUT


def load_config(env: Mapping[str, str]) -> Config:
    user = env.get("SLZB_USER") or None
    password = env.get("SLZB_PASSWORD") or None
    if (user is None) != (password is None):
        raise ConfigError("SLZB_USER and SLZB_PASSWORD must be set together")
    if user is not None and ":" in user:
        raise ConfigError("SLZB_USER must not contain ':'")
    return Config(
        devices=parse_devices(env.get("SLZB_DEVICES", "")),
        user=user,
        password=password,
        timeout=parse_timeout(env.get("SLZB_TIMEOUT", "")),
    )


def parse_devices(text: str) -> dict[str, str]:
    if not text.strip():
        raise ConfigError("SLZB_DEVICES is not set, expected name=host[,name=host]")
    devices: dict[str, str] = {}
    for number, entry in enumerate(text.split(","), start=1):
        name, separator, host = (part.strip() for part in entry.partition("="))
        where = f"SLZB_DEVICES entry {number}"
        if not separator:
            raise ConfigError(f"{where} is not in the form name=host")
        if not NAME_PATTERN.fullmatch(name):
            raise ConfigError(f"{where}: the name must match [a-z0-9_-]{{1,32}}")
        if name in devices:
            raise ConfigError(f"{where}: the name is used twice")
        if not valid_host(host):
            raise ConfigError(
                f"{where}: the host must be a hostname or IPv4 address with an "
                "optional port, without scheme, path or credentials"
            )
        devices[name] = host
    return devices


def valid_host(text: str) -> bool:
    host, separator, port = text.partition(":")
    if separator and not (
        re.fullmatch(r"[0-9]{1,5}", port) and 1 <= int(port) <= 65535
    ):
        return False
    if len(host) > 253:
        return False
    labels = host.split(".")
    if re.fullmatch(r"[0-9]+", labels[-1]):
        # A numeric last label can only be an IPv4 address (RFC 1123).
        try:
            IPv4Address(host)
        except ValueError:
            return False
        return True
    return all(LABEL_PATTERN.fullmatch(label) for label in labels)


def parse_timeout(text: str) -> float:
    if not text.strip():
        return DEFAULT_TIMEOUT
    try:
        timeout = float(text)
    except ValueError:
        timeout = 0.0
    # Written so that NaN is rejected too.
    if not MIN_TIMEOUT <= timeout <= MAX_TIMEOUT:
        raise ConfigError("SLZB_TIMEOUT must be a number of seconds from 1 to 60")
    return timeout
