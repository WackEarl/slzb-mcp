# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- README: state that only devices running SLZB-OS are supported, and when the
  Zigbee version is `null`.

## [0.1.0] - 2026-12-28

### Added

- Read tools `list_devices`, `device_info`, `device_status` and
  `health_summary`.
- Write tools `restart_zigbee` and `reboot_device`, with `dry_run=true` as the
  default. A command is sent once and never repeated automatically.
- Configuration through `SLZB_DEVICES`, `SLZB_USER`, `SLZB_PASSWORD` and
  `SLZB_TIMEOUT`.
