# Bybit Quant for DeepSeek Harness

Install this archive from the **Plugins** panel in DeepSeek Harness. Keep
the archive in a persistent directory because the Profile records its path.
Open **Bybit → Settings → Connect with Bybit OAuth** and select your
subaccount. New installations start on Testnet. Mainnet execution requires
a separate native owner and explicit approval.

Standalone credential and terminal OAuth commands now encrypt sensitive writes.
Old files remain readable; explicit `protect` migrates them without re-entry.
See [key storage, headless setup and rollback](docs/credential-storage.md).

Account and order/fill history tables keep symbols, sides and amounts
intact on narrow screens. Swipe within a table, or focus it with Tab and use the
arrow keys, to read the remaining columns.

The six installed skills have English and Chinese descriptions. Ask for market analysis, a strategy hypothesis, a backtest, a portfolio risk review, an algorithm repository review or an environment status check. You can also select a skill by its registered name in DSH.

## Review a research decision

Open **Bybit → AI Research Team** and look up the job. Since 1.7.2, the job shows
which roles produced accepted reports, which ran without an accepted report,
and which never started. Recorded rejections appear beside the relevant role.
Older jobs retain their accepted reports. If a role's records are missing or
conflict, its status is shown as **Activity unknown**.

An ordinary
research run freezes the portfolio proposal and all seven analyst reports. A
ninth researcher reads that snapshot, records an opposing case and gives a price
threshold with an observation window. The panel links the later observation when
one is available. Price changes in this panel are gross. The strategy research
CLI separately checks fees, funding, executed fills and returns against cash and
passive exposure before a strategy can enter the approval workflow.

## Review a Demo account

In a Demo Profile, **Risk management** reads the selected Demo account. Use
**Risk ledger → Internal paper** for the separate synthetic ledger. Missing Demo
evidence stays unavailable. In **Account and trading**, refresh the Demo book to
inspect reconciled recent fills, or open history and choose orders or fills.
Unknown records differ from a confirmed empty result.

Demo observation is read-only. A local operator must separately configure
`demoEntryControlSocket` for that Demo session to enable protective control.
**Prepare emergency stop** only prepares a conversation draft; send it and review
the one-time DSH approval. A stop freezes new entries. Cancellation applies only
to the separately configured managed-order scope. Accepted requests are not
confirmed cancellations, and pending/unknown orders remain visible. Positions
are not closed by this action.

## Back up dashboard state

Run these commands in the installed Bundle directory with Node.js 22.19 or
later. Set `STATE_FILE` to the absolute path of the Host state file and
`BACKUP_FILE` to the desired backup path.

```sh
npm run backup -- create "$STATE_FILE" "$BACKUP_FILE"
npm run backup -- restore "${BACKUP_FILE}.manifest.json"
```

Omit `BACKUP_FILE` to use `$STATE_FILE.bak`. Restore verifies the checksum
and replaces the state file recorded in the manifest. The Host keeps the
previous dashboard save in `$STATE_FILE.previous`. If a backup is interrupted,
keep the adjacent `.manifest.json.work` directory with its manifest until
the next successful backup. Native trading databases have a separate migration and recovery
procedure. [Platform guide](https://github.com/XueHua-s/dsh_bybit_plugin#readme) · [中文说明](README.zh-CN.md)

## Separate Demo files from older Profiles

Demo defaults now use `$DSH_HOME/bybit-quant/demo/credentials.json` and
`demo/state.json`, with `BYBIT_DEMO_API_KEY` and `BYBIT_DEMO_API_SECRET`.
Missing Demo credentials does not prevent the plugin from loading. Explicit
`credentialsFile`, `stateFile`, `apiKeyEnv` and `apiSecretEnv` settings still take
precedence and must match the selected environment.

Testnet keeps its original root paths and `BYBIT_API_KEY` / `BYBIT_API_SECRET`.
When root files explicitly belong to another environment, Testnet uses
`bybit-quant/testnet/`; its credential CLI and legacy OAuth CLI use that same
target. Mainnet continues to use `bybit-quant/live/`. File credential commands
accept `--env=demo`, `--env=testnet` or `--env=live`; the default is Testnet.

Old files are preserved. A root credential pair marked `env: demo` can be read
for Demo until a new Demo credential file exists. That marker does not establish
the ownership of the adjacent dashboard history. State is reused automatically
only when its own `env` or `environment` marker unambiguously matches the
Profile. Loading reads the old source; the first subsequent dashboard write goes
to the new environment target. It never copies over or edits the old source.
Existing environment targets always win, including an intentionally empty
credential file.

Unmarked older state remains separate local simulation history. To open it,
set the Profile's `stateFile` explicitly to that file's absolute path, for
example `/absolute/path/to/legacy/state.json`, then use `quant_paper` with `action: status` to read the local simulation
book and its retained trades. This does not import venue fills or establish a Demo account ledger.
The explicit path is a normal writable dashboard state target; back it up before
making changes if you need to preserve its original bytes. Contradictory or
foreign environment markers are rejected instead of renaming or replacing the
file. No legacy file is moved or assigned an environment by guesswork.
