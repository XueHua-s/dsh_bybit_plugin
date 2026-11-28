# DSH Bybit read tools build report

2026-11-23. This increment implements the six named Bybit reads in §17 and their part of AT-027. [Design](../features/DESIGN_DSH_BYBIT_READ_TOOLS.md)

Public calls use a fixed market origin without resolving credentials. Signed calls use the configured Host credential source and account origin. Each operation is a GET. The new tools declare closed success and error schemas and return scoped facts, exact decimal strings and page continuation where available. Both README files document the named entry points and environment routing.

## Verify Gate

| Command | Exit | Result |
| --- | --- | --- |
| `node apps/dsh-plugin/test/bybit-read-tools.ts` | 0 | Host fixture tested all six entry points and each market data variant, response schemas, routing, missing credentials, cancellation, invalid input, malformed venue replies and pagination. An initial run exited 1 because it assumed credential variable names absent from the fixture configuration. The fixture config now declares independent mock names for each environment. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | Workspace build, lint, source and test typechecks, mocked tests, Bundle and SDK verification, and Git tooling checks passed. |
| `env -i PATH="$PATH" LANG=C.UTF-8 node --input-type=module` with a temporary Host, a Testnet-only fetch guard, and registered public tools | 0 | Eight real Testnet cases passed. They covered server time, linear and filtered spot catalogues, and all five data kinds for BTCUSDT. The guard required unsigned HTTPS GET to the Testnet origin. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | Official DSH 0.2.2-rc.5 installed 1.4.5, hot-upgraded to synthetic 1.4.6, restored it after rejecting the broken 1.4.7, and uninstalled. All six named reads registered and stopped with the Host. The installed read tool rejected unsupported input. CLI downgrade and removal worked. User-state fixture hashes were preserved. No exchange requests occurred. |
| `pnpm run security:deps`, `pnpm run sbom`, `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs regenerated. No known dependency vulnerabilities reported. Python skipped six editable workspace distributions. |
| `git diff --check` and `gitleaks git --no-banner --redact --log-opts='--all'` | 0 | No whitespace errors or detected history leaks. A separate `gitleaks stdin --no-banner --redact` scan on tracked and non-ignored untracked text also exited 0. |

## Open acceptance

Signed account, position and order cases use Mock credentials and responses. Authenticated exchange reads with a provisioned Testnet account remain unverified in this increment. See the [market analysis increment](BUILD_REPORT_DSH_MARKET_ANALYSIS_TOOLS.md) for the next group. Strategy, research and trading tools require their own acceptance. The active Profile and remote release were untouched. The independent BTCUSDT paper retry was still recording at the time of this check.
