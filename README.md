<p align="center">
<a href="https://github.com/jae-labs/ha-eufy-mower-e15/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/jae-labs/ha-eufy-mower-e15/ci.yml?branch=main&label=CI" alt="CI"></a>
<a href="https://app.codecov.io/gh/jae-labs/ha-eufy-mower-e15"><img src="https://codecov.io/gh/jae-labs/ha-eufy-mower-e15/branch/main/graph/badge.svg" alt="Integration test coverage"></a>
<a href="https://github.com/jae-labs/ha-eufy-mower-e15/releases"><img src="https://img.shields.io/github/v/release/jae-labs/ha-eufy-mower-e15" alt="Release"></a>
<a href="LICENSE"><img src="https://img.shields.io/github/license/jae-labs/ha-eufy-mower-e15" alt="License"></a>
<a href="https://github.com/jae-labs/ha-eufy-mower-e15/issues"><img src="https://img.shields.io/github/issues/jae-labs/ha-eufy-mower-e15" alt="GitHub issues"></a>
<a href="https://github.com/jae-labs/ha-eufy-mower-e15/stargazers"><img src="https://img.shields.io/github/stars/jae-labs/ha-eufy-mower-e15" alt="GitHub stars"></a>
<a href="https://github.com/jae-labs/ha-eufy-mower-e15/network"><img src="https://img.shields.io/github/forks/jae-labs/ha-eufy-mower-e15" alt="GitHub forks"></a>
<a href="https://www.home-assistant.io"><img src="https://img.shields.io/badge/Home%20Assistant-custom%20integration-41bdf5?logo=homeassistant&logoColor=white" alt="Home Assistant"></a>
<a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-custom-41bdf5?logo=homeassistantcommunitystore&logoColor=white" alt="HACS"></a>
<a href="https://buymeacoffee.com/luiz1361"><img src="https://img.shields.io/badge/Buy%20Me%20A%20Coffee-donate-orange.svg?logo=buymeacoffee" alt="Buy Me A Coffee"></a>
</p>

Standalone Home Assistant custom integration dedicated exclusively to the **eufy Robot Lawn Mower E15 (`T2880`)**.

Polls the Eufy Clean / Tuya Cloud HTTPS API directly (`tuya.m.device.dp.get` / `dp.publish`).

## Stack

- Python, Home Assistant
- `aiohttp` and `cryptography`
- Eufy Clean (`home-api.eufylife.com`) + Tuya Cloud signed HTTPS API
- Pytest and Ruff

## Entities

Malformed readings are ignored without discarding the other sensor readings in the same report.
Battery and Map save progress readings outside 0–100% leave the previous reading unchanged.
Negative Blade used time and Station used time readings are ignored, but genuine zero-minute resets are accepted.

| Platform | Entities |
| --- | --- |
| `sensor` | Battery (`DP 8`), Cut height (`DP 110`), Wi-Fi signal (`DP 109`), Network (`DP 134`), Speaker volume (`DP 26`), Blade used time (`DP 126`), Station used time (`DP 125`), Work angle (`DP 131`), Edge distance (`DP 139`), Map save progress (`DP 118`) |
| `binary_sensor` | Child lock (`DP 47`), Rain auto-return (`DP 101`), Edge trim (`DP 128`), Fixed mowing angle (`DP 130`), Smart no-go zones (`DP 132`), Bird's-eye view capture (`DP 133`), Cellular enabled (`DP 137`), GPS anti-theft (`DP 140`), Sparse lawn optimization (`DP 141`) |
| `button` | Start mowing, Pause mowing, Resume mowing, Return to dock |

## Quick Start

Home Assistant compatibility is declared in [`hacs.json`](hacs.json).

### Home Assistant (HACS / Marketplace)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=jae-labs&repository=ha-eufy-mower-e15&category=integration)

1. Add `https://github.com/jae-labs/ha-eufy-mower-e15` as a custom **Integration** repository in HACS / Marketplace.
2. Install **Eufy Lawn Mower E15** and restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration → Eufy Lawn Mower E15** and sign in with your Eufy Clean account (leave Device ID blank for auto-discovery).

### Local Development

Python requirements are in [`pyproject.toml`](pyproject.toml) and the development version is in
[`.python-version`](.python-version). Use [`uv`](https://docs.astral.sh/uv/) with [`uv.lock`](uv.lock).

1. Run the test suite.

   ```bash
   uv run --locked --no-build pytest -v
   ```

2. Run the linter.

   ```bash
   uv run --locked --no-build ruff check .
   ```

Common commands:

| Command | Purpose |
| --- | --- |
| `uv run --locked --no-build pytest -v` | Run unit tests |
| `uv run --locked --no-build ruff check .` | Run Ruff lint checks |
| `python3 -m py_compile custom_components/eufy_mower_e15/*.py custom_components/eufy_mower_e15/api/*.py` | Verify syntax |

## Project Structure

```text
custom_components/eufy_mower_e15/
  __init__.py                  integration setup and unload
  const.py                     domain, T2880 / Tuya product ID, and DP constants
  config_flow.py               credentials, optional Device ID override, and reauth flow
  coordinator.py               60s Tuya DP polling and command dispatch
  entity.py                    shared DeviceInfo base entity
  sensor.py                    10 scalar mower sensors
  binary_sensor.py             9 boolean mower setting binary sensors
  button.py                    4 mower action buttons
  api/client.py                Eufy Clean login, Tuya HMAC-SHA256 signing, discovery, DP get/publish
  manifest.json                Home Assistant integration manifest
  strings.json                 UI strings
  translations/en.json         English translations
tests/                         unit tests for Tuya signing, RSA derivation, DP parsing, and discovery
hacs.json                      HACS metadata
pyproject.toml                 test dependency declarations and pytest/Ruff configuration
uv.lock                        locked development and CI dependencies
```

## Contributing

See [CONTRIBUTING.md](https://github.com/jae-labs/ha-eufy-mower-e15?tab=contributing-ov-file).

## Agent Notes

See [AGENTS.md](AGENTS.md).

## License

See [LICENSE](LICENSE).

## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=jae-labs/ha-eufy-mower-e15&type=date&legend=top-left)](https://www.star-history.com/#jae-labs/ha-eufy-mower-e15&type=date&legend=top-left)
