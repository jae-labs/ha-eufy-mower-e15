# AGENTS.md

## Overview

- Standalone Home Assistant custom integration (`eufy_mower_e15`) exclusively for the eufy Robot Lawn Mower E15 (`T2880` / Tuya product `bvxrcjxom787vnit`).
- Direct Eufy Clean (`home-api.eufylife.com`) login + Tuya Cloud signed HTTPS polling (`tuya.m.device.dp.get` / `dp.publish`).

## Commands

- `uv run --locked --no-build ruff check .` — lint
- `lefthook run pre-commit` — run configured pre-commit checks (`lefthook.yml`)

## Constraints

- Scope strictly to `T2880` / `bvxrcjxom787vnit`; ignore all other devices.
- Pass `gid` as a URL query parameter on `tuya.m.my.group.device.list`, never inside `postData`.
- Keep zero external pip dependencies beyond Home Assistant's bundled `aiohttp` and `cryptography`. Commit `uv.lock` whenever development dependencies change.
- All code changes must go through a pull request with passing CI checks; merge only after CI passes.
- Every time code changes, scan and update affected docs and CI workflows in the same change.

## Testing

Follow the [JAE Labs testing guidelines](https://github.com/jae-labs/.github/blob/main/AGENTS.md#testing).

- Run `uv run --locked --no-build pytest -v` for unit tests.

## Engineering Principles & Org Standards

Follow the shared JAE Labs [engineering principles](https://github.com/jae-labs/.github/blob/main/AGENTS.md#engineering-principles), [CI and security](https://github.com/jae-labs/.github/blob/main/AGENTS.md#ci-and-security), [dependencies and releases](https://github.com/jae-labs/.github/blob/main/AGENTS.md#dependencies-and-releases), and [pull request rules](https://github.com/jae-labs/.github/blob/main/AGENTS.md#pull-requests).
