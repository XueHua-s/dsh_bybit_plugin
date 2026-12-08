# Frozen Testnet cohort for multi-instrument research

The research CLI now seals observed trading membership, two to eight
predeclared instruments, strategies, costs and split sizes. The first
scored signal is anchored to the UTC hour following the catalogue
observation. Collection and replay require the complete interval for
every originally selected instrument. Missing and substituted inputs
refuse the comparison before Nautilus runs.
[Design](../features/DESIGN_RESEARCH_FROZEN_COHORT.md)
[Runbook](../../docs/runbooks/strategy-research-approval.md#compare-a-frozen-instrument-cohort)

## Public Testnet observation

The workspace CLI observed 827 trading USDT perpetuals at
2026-11-29 14:45:47.728 UTC. The plan selects BTCUSDT and ETHUSDT to
compare the built-in SMA crossover and Alpha158 subset. The first
signal cutoff is 2026-11-29 15:00 UTC. The last required candle
closes at 2026-12-04 17:00 UTC, or 2026-12-05 01:00 in Singapore.
The file SHA-256 is
`0d49fe02e1a7b804c5cebeff3789bb278180af9dd1a4cac99e6b0d7797d644b9`.
[Sealed roster and declaration](evidence/testnet-public-cohort-2026-11-29.json)

At 15:00:09.375 UTC the packaged code obtained 128 closed warm-up
candles per member and their settled funding through the identical
15:00 UTC cutoff. The public observation is stored with the other
study artifacts under the engine's research output directory.
The warm-up file SHA-256 is
`702733a256436ddbd51c49cec64b548e3edf271d3f4e2321a754433280a3048e`.

## Verification

| Command | Exit | Observed result |
| --- | ---: | --- |
| `quant-engine-research cohort-schema` | 0 | The public CLI exports the declared members, strategies, costs and splits schema. |
| `quant-engine-research cohort-freeze --spec <spec> --output <cohort>` | 0 | Captured the live public catalogue. The evidence copy matched the published bytes and its internal digest. |
| `quant-engine-research cohort-replay --cohort <cohort> --input <older-btc> --input <older-eth>` | 1 | Refused `cohort_window_mismatch` from real archived Testnet market data after aligning the input sizes and assumptions. The command emitted no research result. |
| `quant-engine-research cohort-collect --cohort <cohort> --output <future-archive>` | 1 | Refused `cohort_window_open` before publishing an archive. |
| Packaged `BybitPaperMarket.history` from the first planned bar through the first cutoff | 0 | Live Testnet inputs for BTCUSDT and ETHUSDT reached the expected closed boundary. Verified the full 128-hour warm-up for each using public candle and settled funding APIs. |
| `uv run --project python --locked --no-sync pytest -q --tb=short <cohort, catalogue and pair tests>` | 0 | Nine passed. The tests cover paginated membership, a mixed observation timestamp, post-freeze modification, missing and substituted members, early input, mismatched costs, and all-or-nothing publication. Four focused fixture replays matched the original native per-window trace digests. |
| `uv build --project python --all-packages --wheel --offline` and `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow <extracted-wheels>` | 0 / 0 | Six wheels built and passed the credential scan. |
| `sandbox-exec` with networking and reads of the Bybit state directories denied, `env -i`, built wheels and `cohort-replay`, followed by `cmp` | 0 / 0 | The complete two-symbol fixture replay from packaged code matched the editable-run bytes. Report file SHA-256 `358cd301372ee2fffa34f0ef87937ed93ff9b839c3b40ac5882dd4ba0f6ab256`. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`, `pack`, `bundle:check --archive <archive>` and archive credential scan | 0 / 0 / 0 / 0 | Official DSH 0.2.2-rc.5 verified install, upgrade, rollback of a rejected update, downgrade and removal in a disposable profile. Managed OAuth and user state checks passed. The archive has SHA-256 `d3f2e63fe7154a8e2e4d32052d826df1b911ac4a42ccb8acbd9c45c2f0113d89`. |
| `pnpm run sbom` and `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | Regenerated inventories of 234 npm and 252 Python components. |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | Build, lint, strict types, OpenAPI, SDK, dependency and credential gates passed. Default Python reported 1,039 passed and 57 skipped. |
| Existing protected Testnet OAuth binding, `quant-engine-bybit-owner preflight` | 1 | Signed read-only recheck took 7.2 seconds. Bybit evidence still returned `ip_binding_missing`, `permissions_unknown_or_excessive` and no positive available funds. The credential file checksum remained identical and the preflight disallowed submission. |

The live forward comparison awaits the frozen window's candle and funding
close. The receipt describes two declared instruments. Estimating historical
market-wide membership requires separately archived catalogue observations.
Actual Testnet execution and post-fill reconciliation await account
admission. [Account evidence](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)
