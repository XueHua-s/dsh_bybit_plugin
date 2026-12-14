# Bybit Quant for DeepSeek Harness

Bundle 1.8.5 · Python engine 0.5.5

Install this archive from the **Plugins** panel in DeepSeek Harness. Keep
the archive in a persistent directory because the Profile records its path.
Open **Bybit → Settings → Connect with Bybit OAuth** and select your
subaccount by UID. For a missed callback, enter the code from this attempt
in local Settings and choose **Exchange code** within five minutes. Use
**I already have an access token** only for an exchanged token. New installations start on Testnet. Mainnet execution requires
a separate native owner and explicit approval.

The OAuth connection above needs no extra configuration Bundle.
The official **Plugin Manager** manages installation, enabling, replacement and removal.
Keep its managed Profile files unchanged.

## Advanced nonsecret configuration

Use a separate configuration-only Bundle only when connecting a native service or changing advanced settings.

1. Have the deployment operator preserve the complete current `bybit-quant` Host config and check higher-priority overrides. The configuration patch replaces the config object. Omitted settings are not automatically merged.
2. Prepare a separate local Bundle with its own name and version. Its manifest declares `dsh.bundle.patch`. Its patch targets `bybit-quant` and supplies the complete config. Include only nonsecret settings and paths.
3. Install and enable the Bybit Quant product first. Then install the configuration Bundle through the Plugins panel and select **Enable now** when offered. Keep both archives in persistent storage.
4. Restart DSH if requested. Open **Bybit → Settings** to check the environment. Use **System and runtime status → Check engine** for a connected public engine.

For upgrade or rollback, retain the configuration archive. Remove its layer through the manager before replacing the product. Install and enable the chosen product archive. Reinstall and enable the retained configuration Bundle after it. Verify the resulting settings before resuming services.

[Prepare a configuration-only Bundle](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/desktop-public-market.md#apply-a-configuration-only-bundle) · [Install, replace and roll back](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/dsh-bundle-upgrade.md#install-or-replace)

## Execution and scheduling boundary

`bybit_trade` is preview-only in every environment. `dryRun: false` returns
`execution_authority_unavailable` without submitting. Separately configured and authorized
native Testnet or Mainnet owners can submit scoped orders only after account, grant,
reconciliation and risk checks. OAuth alone does not authorize execution. Mainnet is protected
by default, and a connection or accepted request does not guarantee a fill. See the
[Testnet owner guide](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/testnet-reconciliation-owner.md) and [Mainnet owner guide](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/mainnet-reconciliation-owner.md) for their separate controls.

`aiBackgroundLoopEnabled` defaults to false. Ordinary Testnet cycles record simulated decisions.
Internal-paper mode uses its separate synthetic service. Native Testnet strategy requests require
`testnetProposalSocket`, the matching owner, an active operator grant and admitted strategy evidence.
In Live, the loop uses `mainnetProposalSocket` and an expiring grant for the owner's reviewed
strategy roster. Each cycle can propose one target. The owner checks signed evidence and limits
before Nautilus can submit an entry or a capped reduce-only exit.

For Mainnet, install all six wheels from the same verified download in a fresh Python 3.12
environment. Engine 0.5.5 requires quant-execution 0.1.1 or later. Older wheels may lack
the proxy module needed at startup. This download includes quant-data 0.2.2 for use with
Alembic revision `0035_mainnet_proposal_timing`. Keep the previous environment for rollback.

For a Mainnet rollout, authorize from the Bybit main account and select the existing AI subaccount by UID.
Use **Link the independent Mainnet engine** with the local launcher's one-time code to create an encrypted
source for preflight. The owner checks the signed permission list
and refuses extra scopes such as wallet transfers. Keep the scheduler off while verifying
signed reads and protected startup. [Mainnet OAuth setup](https://github.com/XueHua-s/dsh_bybit_plugin/blob/codex/bybit-ai-quant-sdd/docs/runbooks/mainnet-reconciliation-owner.md#connect-with-bybit-oauth)

Complete the first native order locally, then confirm the venue order and fill against the ledger
before enabling unattended scheduling. [Mainnet owner guide](https://github.com/XueHua-s/dsh_bybit_plugin/blob/codex/bybit-ai-quant-sdd/docs/runbooks/mainnet-reconciliation-owner.md#verify-the-first-mainnet-order-locally)

Ordinary charts, backtests and local paper/AI tools use public Mainnet prices. The Testnet
instruments/watchlist panel and research team use public Testnet data. That panel uses Mainnet
data in Demo/Live. Signed account views come from the selected owner. Installing the Bundle
does not start the independent Python market or account services.

Standalone credential and terminal OAuth commands now encrypt sensitive writes.
Old files remain readable. Explicit `protect` migrates them without re-entry.
See [key storage, headless setup and rollback](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/credential-storage.md).

Account and order/fill history tables keep symbols, sides and amounts
intact on narrow screens. Swipe within a table, or focus it with Tab and use the
arrow keys, to read the remaining columns.

The six installed skills have English and Chinese descriptions. Ask for market analysis, a strategy hypothesis, a backtest, a portfolio risk review, an algorithm repository review or an environment status check. You can also select a skill by its registered name in DSH.

For a direct repository check, open **Bybit → AI Research Team → Repository source evidence** in a Testnet configuration with AI enabled. Paste a reviewed repository name/root URL or an exact GitHub blob/raw file URL, optionally fill the reviewed revision and exact path, then click **Check source**. This reads the fixed sources directly without asking a model to choose tool arguments. A root URL uses the labeled dated default core file; use `README.md` to check project purpose. File URLs retain their ref/path, and conflicting selectors are rejected.

Inspect source, the additional implementation entry (when supplied), every license/notice and each version proof separately. Cards show complete expected/observed SHA256 values, check time, byte counts, and plain-text excerpt/truncation state. A selected target is not proof that any file matched; missing or mismatched files stay explicit. Reviewed-file choices fill the form but require another explicit click to read. Editing the query clears the old result. This view performs no complete-workflow/legal review and accesses no trading account.

## Identify chart data

In a new Testnet Profile, **Trading environment · Testnet** identifies the account environment. The price and candles come from **Market data · Bybit public Mainnet**. The native Testnet engine reads its own public Testnet feed. Switching the symbol, market or interval clears the previous price and source until the next snapshot arrives. A missing quote, a custom endpoint or an older Host that omits the source shows **Source unknown**.

## Review a research decision

Open **Bybit → AI Research Team** and look up the job. Since 1.7.2, the job shows
which roles produced accepted reports, which ran without an accepted report,
and which never started. Recorded rejections appear beside the relevant role.
Older jobs retain their accepted reports. If a role's records are missing or
conflict, its status is shown as **Activity unknown**.

Only a completed job with a terminal proposal shows a **Final research proposal**.
A **Frozen draft** remains readable during independent review or after a failed,
timed-out or unsealed run. The card identifies the draft as retained for review.
The panel also shows when a final proposal is unavailable. Historical completed reports keep their original expiry and are marked
**Expired** when appropriate; reading them does not renew a suggestion.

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
**Prepare emergency stop** only prepares a conversation draft. Send it and review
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
procedure. [Backup and upgrade procedure](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/dsh-bundle-upgrade.md)

## Separate Demo files from older Profiles

Default Host files live under `$DSH_HOME/bybit-quant/`, or `~/.dsh/bybit-quant/` when DSH_HOME is unset. The local simulated history is separate from each native owner database.

Demo defaults now use `$DSH_HOME/bybit-quant/demo/credentials.json` and
`demo/state.json`, with `BYBIT_DEMO_API_KEY` and `BYBIT_DEMO_API_SECRET`.
Missing Demo credentials does not prevent the plugin from loading. Explicit
`credentialsFile`, `stateFile`, `apiKeyEnv` and `apiSecretEnv` settings still take
precedence and must match the selected environment.

Testnet keeps its original root paths and `BYBIT_API_KEY` / `BYBIT_API_SECRET`.
When root files explicitly belong to another environment, Testnet uses
`bybit-quant/testnet/`. Its credential CLI and legacy OAuth CLI use that same
target. Mainnet continues to use `bybit-quant/live/`. File credential commands
accept `--env=demo`, `--env=testnet` or `--env=live`. The default is Testnet.

Old files are preserved. A root credential pair marked `env: demo` can be read
for Demo until a new Demo credential file exists. That marker does not establish
the ownership of the adjacent dashboard history. State is reused automatically
only when its own `env` or `environment` marker unambiguously matches the
Profile. Loading reads the old source. The first subsequent dashboard write goes
to the new environment target. It never copies over or edits the old source.
Existing environment targets always win, including an intentionally empty
credential file.

Unmarked older state remains separate local simulation history. To open it,
use the configuration-only Bundle procedure above to set `stateFile` explicitly to that file's absolute path, for
example `/absolute/path/to/legacy/state.json`, then use `quant_paper` with `action: status` to read the local simulation
book and its retained trades. This does not import venue fills or establish a Demo account ledger.
The explicit path is a normal writable dashboard state target. Back it up before
making changes if you need to preserve its original bytes. Contradictory or
foreign environment markers are rejected instead of renaming or replacing the
file. No legacy file is moved or assigned an environment by guesswork.
