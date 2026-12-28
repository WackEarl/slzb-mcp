import pytest

from slzb_mcp.config import ConfigError, load_config


def test_devices_and_defaults():
    config = load_config(
        {"SLZB_DEVICES": "coordinator=192.0.2.10, attic_1=slzb-attic.example:8080"}
    )
    assert config.devices == {
        "coordinator": "192.0.2.10",
        "attic_1": "slzb-attic.example:8080",
    }
    assert config.timeout == 10
    assert config.user is None
    assert config.password is None


@pytest.mark.parametrize(
    "devices",
    [
        "",
        "  ",
        "192.0.2.10",
        "a=192.0.2.10,",
        "a=192.0.2.10,a=192.0.2.11",
        "Upper=192.0.2.10",
        "x" * 33 + "=192.0.2.10",
        "=192.0.2.10",
        "a=",
        "a=http://192.0.2.10",
        "a=192.0.2.10/api2",
        "a=user:s3cret@192.0.2.10",
        "a=s3cret@192.0.2.10",
        "a=192.0.2.10:0",
        "a=192.0.2.10:65536",
        "a=192.0.2.10:",
        "a=192.0.2.300",
        "a=192.0.2",
        "a=[2001:db8::1]",
        "a=2001:db8::1",
        "a=host_name",
        "a=host?x",
        "a=host\nname",
    ],
)
def test_invalid_devices(devices):
    with pytest.raises(ConfigError, match="SLZB_DEVICES") as caught:
        load_config({"SLZB_DEVICES": devices})
    assert "s3cret" not in str(caught.value)


def test_missing_devices():
    with pytest.raises(ConfigError, match="SLZB_DEVICES"):
        load_config({})


@pytest.mark.parametrize(
    "extra",
    [
        {"SLZB_USER": "admin"},
        {"SLZB_PASSWORD": "s3cret"},
        {"SLZB_USER": "admin", "SLZB_PASSWORD": ""},
        {"SLZB_USER": "ad:min", "SLZB_PASSWORD": "s3cret"},
    ],
)
def test_invalid_credentials(extra):
    with pytest.raises(ConfigError, match="SLZB_USER") as caught:
        load_config({"SLZB_DEVICES": "a=192.0.2.10", **extra})
    assert "s3cret" not in str(caught.value)


def test_password_is_not_in_repr():
    config = load_config(
        {
            "SLZB_DEVICES": "a=192.0.2.10",
            "SLZB_USER": "admin",
            "SLZB_PASSWORD": "s3cret",
        }
    )
    assert config.password == "s3cret"
    assert "s3cret" not in repr(config)


@pytest.mark.parametrize(("text", "value"), [("1", 1), ("60", 60), ("2.5", 2.5)])
def test_timeout(text, value):
    config = load_config({"SLZB_DEVICES": "a=192.0.2.10", "SLZB_TIMEOUT": text})
    assert config.timeout == value


@pytest.mark.parametrize("text", ["0", "0.5", "61", "-1", "nan", "inf", "ten"])
def test_invalid_timeout(text):
    with pytest.raises(ConfigError, match="SLZB_TIMEOUT"):
        load_config({"SLZB_DEVICES": "a=192.0.2.10", "SLZB_TIMEOUT": text})
