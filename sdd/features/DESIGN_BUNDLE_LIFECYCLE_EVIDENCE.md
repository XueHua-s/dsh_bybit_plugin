# Bundle lifecycle acceptance

The original Bundle requirement and the existing Bybit Define require official
installation, upgrade, removal and preservation of user data. The existing
CLI smoke uses a credential filename the Host does not use and checks hashes
only after combined operations. It cannot locate the step that changed data.

Keep fixture creation, package operations and verification inside the existing
disposable CLI smoke. Seed the real state and credential paths with synthetic
data, including the isolated live directory. Verify state immediately after
each operation. Reinstall the original archive over the upgraded package to
exercise an explicit CLI downgrade. Confirm the effective profile and installed
version at each stage. This checks caller-directed rollback of the package
version. Automatic recovery from a failed Host update remains a separate gate.

For the Host gate, extend the same entry point with a second disposable SDK
profile. An invocation-only Cordis overlay enables the installed HMR and loads
a small test plugin. The test calls the registered `plugin_manager` tool for
installation and removal and calls the same official `pluginManager.updateBundle`
service used by the UI. A loopback package registry serves the original
archive, a version-only upgrade, and an archive whose installed manifest
lacks the Bundle declaration advertised by its registry metadata. This
exercises recovery after installation begins. Check runtime tool presence,
installed version, lifecycle results, and user-state hashes after each phase.
Keep the fixture registry and in-runtime probe behind one runner so the CLI
test does not have to understand protocol or lifecycle details.

Manifest: lifecycle smoke, Host smoke runner and invocation-only probe,
English and Chinese README, and the lifecycle receipt.
Production persistence, package versions and Harness-managed files are outside
the change. The verification gate uses the official installed CLI, TypeScript
checks and the existing Bundle verify command.

## Local process verification drift

The full Python gate returned HTTP 502 in synthetic process tests. HTTPX
transport inspection showed that system proxy discovery selected a proxy
for `127.0.0.1` on this host. The test contract requires direct loopback to
the service child process. Disable ambient proxy configuration at the
one-shot HTTPX request sites in `test_paper_process.py` and
`test_paper_capability_process.py`. This retains each request's existing
client lifetime, headers, deadlines and assertions. Verify both suites
without a shell-level proxy override and rerun the Python workspace gate.

Execute o **SDD Build by RDD**.

## Installed operator commands

The 1.4.10 Desktop installation passes Host and Client checks, yet each of
its four operator commands exits before reaching its handler. Node refuses
to strip TypeScript in an installed dependency, and the OAuth and backup
scripts also reference source files absent from the archive. The package
manifest lists a README that the archive does not contain.

Build the four existing TypeScript commands as JavaScript entries alongside
their shared Host modules. Preserve their package-script names and include
short English and Chinese instructions in the archive. Credential status
reports presence only. Test the package scripts under an installed
`node_modules` path with isolated state, including a backup and restore
and rejection of a modified backup. Assign this artifact version 1.4.11
so the previous Desktop archive stays available for rollback.

## Installed dashboard interaction, 2026-12-02

Chrome reproduced three differences between the intended dashboard and the
installed 1.4.11 archive. Before the first Testnet response, the header claimed
Demo and missing credentials. After selecting ETH and receiving HTTP 503, the
panel displayed the previous BTC price. At a 320 CSS-pixel viewport the closed
dashboard occupied 348 pixels.

Bind every quote, candle series, observation time and fetch error to its symbol,
market and interval. Retire superseded requests immediately. Keep independent
account navigation mounted across chart changes once the Host identifies the
Profile. Render unknown financial and connection state explicitly until observed.
Let grids and filters fit the space provided by DSH, and scroll wide data tables
inside their cards. Exercise these transitions and the main dashboard controls
in a clean Profile installed by the official manager. Issue a separate 1.4.12
archive while preserving the 1.4.11 receipt and the customized Desktop.

Restarting the disposable Host with Chrome still connected also produced
`Identifier 'VENUE_HISTORY_PANEL_PATH' has already been declared`. DSH loads
the Client as a classic script and can reevaluate it in the same window after
reconnection. Scope the compiled Client to one invocation and exercise two
loads in the same JavaScript realm. Host modules retain their Node ESM format.

At 390 pixels the SVG fit its card but a price label measured 3.28 CSS pixels
after its coordinate transform. Size the plot from its rendered container and
keep the axis labels legible while the user resizes the window or sidebar.

## Dashboard backup recovery

The 1.4.12 installed CLI created a valid default backup. Two ordinary Host state saves subsequently replaced its payload at `state.json.bak` and restore exited 1. An explicit backup update also exited 1 when its existing manifest was read-only, after it had already replaced the previous payload. The old manifest could no longer restore. These outcomes violate the requirement to preserve user state.

Reserve `.bak` for operator snapshots and write the Host's rolling previous state to `.previous`. Preserve the v1 sidecar, raw backup path and SHA-256 verification so existing backups and earlier Bundle restore commands remain usable. Before replacing a committed pair, retain its verified payload until the new manifest is atomically published. Use the project's OS-released SQLite lease pattern to serialize writers. Restore must also work from a read-only backup directory. Exercise two real state saves, a killed writer, competing processes, corruption and an earlier installed CLI. Ship the change separately from the retained 1.4.12 archive.
