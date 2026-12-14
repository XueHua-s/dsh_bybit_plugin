# SEC14-01 and repeated Risk panel reconciliation

Baseline: frozen 1.6.0 commit `87adb34a2c9c3162cdee7fb5046bbd1085179202`.
Implementation is authorized only in `$WORKTREE`.
Original worktree, existing user Profiles, credentials and Keychain remain untouched.
This is the TS complement to [native storage design](DESIGN_NATIVE_SECRET_PERSISTENCE.md).

## Drift and accepted requirements

Independent Chrome review reproduced accumulating Risk panels: Risk and exchange book
were sibling components with identical environment keys. They must have distinct stable
role/environment identity throughout ordinary snapshot polling, refresh and environment
change. Independent §14 review reproduced 0600 plaintext standalone API pairs, terminal
OAuth access/refresh tokens and pending PKCE records. File permissions alone do not meet
the approved secure-storage requirement. DSH-managed credential/OAuth services remain
preferred. No trading permission, native control path or account authorization changes.

New sensitive writes must be authenticated ciphertext, with independent key custody;
missing secure storage refuses writes while preserving originals. Old plaintext is read
without implicit migration or key initialization. Explicit `protect` migrates a valid
existing record without re-entry, verifies a full decrypt round trip and atomically
replaces only the unchanged source. Already encrypted files authenticate and remain
byte-identical. No plaintext temporary file, backup, secret argument or diagnostic.

## Shared protocol

AES-256-GCM; random 12-byte nonce, 16-byte authentication tag, complete JSON plaintext
limited to 16,384 bytes; on-disk JSON limited to 32,768 bytes. Exactly eight envelope keys:
`format`, `purpose`, `environment`, `context`, `key_id`, `nonce`, `ciphertext`, `tag`.
`format=bybit-quant-secret-v1`, `key_id=local-master-v1`. Purposes are
`bybit-credentials`, `bybit-oauth-token`, `bybit-oauth-init`, `bybit-oauth-callback`,
`native-owner`; environment is `demo`, `testnet` or `live`. Native context is the expected
Profile ref, otherwise empty. UTF-8 AAD is the compact JSON array
`[format,purpose,environment,context,key_id]`. Expected scope comes from the caller.
Nonce/tag/ciphertext use canonical standard base64; extra/duplicate keys, bad UTF-8,
wrong scope, authentication failure and invalid bounds fail closed. Legacy payload
environment/UID checks continue after decryption. No envelope header grants authority.

`BYBIT_QUANT_VAULT_KEY_FILE` selects an independent operator-owned 0400/0600 regular
file containing canonical standard base64 decoding to exactly 32 bytes, optionally one
LF. Its explicit failure never falls back. Both key and record paths use the same safe
physical ancestor identity before rejecting keys in the record directory or subtree;
missing destination suffixes need not exist. All user-controlled symlinks are rejected.
Only root-owned macOS `/tmp` and `/var` aliases resolving to their exact `/private`
counterparts are normalized. File descriptor reads are bounded and no-follow.

Without an explicit mount, macOS uses service `bybit-quant.local-vault`, account
`local-master-v1` in the current user's Keychain. Only fixed `/usr/bin/security`, no
shell: lookup, then an atomic add **without `-U`**, then readback. The candidate is sent
through documented interactive stdin, never argv; concurrent creators read the same
winner. Decryption never creates a replacement. Existing malformed/locked items cannot
be overwritten. System subprocess output is captured privately, bounded and sanitized.
Linux/headless first release uses the protected mount; automatic Secret Service is
not implemented. This scope was explicitly accepted by the coordinator. Apple documents
interactive stdin and update semantics in its [security manual source](https://github.com/apple-oss-distributions/Security/blob/main/SecurityTool/macOS/security.1).

## Module boundaries and publication

`credential-envelope` owns wire validation and AEAD; `credential-key-store` owns custody
and safe physical path identity; `credential-vault` exposes passive read and atomic
update/protect. `bybit-private-json` handles safe snapshots and publishes **only complete
ciphertext envelopes**, with fsync, inode/time/size plus byte comparison before rename.
Its temporary files contain ciphertext exclusively. `credential-lease` uses the existing
backup architecture: private secret-free SQLite file, fixed `BEGIN IMMEDIATE`, bounded
busy timeout, no extensions/trusted schema, OS release after a crash. An in-process queue
prevents sync SQLite waiting from blocking another awaited write in the same process.
The lease workspace persists and is never recursively removed. An external noncooperative
editor is not subject to an advisory transaction; source identity and bytes are checked
immediately before publication, rather than claiming filesystem-wide compare-and-swap.

Host resolves managed OAuth, then Harness variables, then complete standalone fallback.
Unavailable protected fallback can leave the normal empty/managed Profile readable;
attempted fallback signing fails without a key. Existing malformed plaintext scope rules
remain strict. Environment routing can inspect a public environment header to choose a
storage directory, but decryption always authenticates the expected environment.
OAuth pending verifier/callback and refreshed tokens all use explicit purposes. A failed
new start preserves an old callback until the new encrypted init is committed. Migration
is per file; a later OAuth failure can follow earlier completed migrations and is reported.

Complexity assessment: 9/10. Seven Quick Diagnostic rows pass: each module has one
responsibility, interfaces are smaller than implementations, implementation changes stay
behind the vault boundary, comments state guarantees, design tradeoffs are actively reviewed,
each module owns a decision, and boundaries are documented for newcomers. The remaining
row (measuring 10–20% time on design improvement) was not instrumented; 10/10 would require
that evidence, not another abstraction. OS custody and advisory concurrency remain explicit
limitations, not claims hidden in CLI or trading modules.

## File manifest and verification

- `src/client.ts`: two role/environment keys. `test/client-reconciliation.ts`: actual
  React 19.3.1 reconciler through registered main Client, repeated normal polls/refresh,
  failure/recovery and Demo/Testnet/Mainnet switching; old double-key variant must fail.
- Four `src/lib/credential-*` modules plus `bybit-private-json.ts`: secure boundary;
  `environment-storage.ts`, `host-config.ts`, `host-runtime.ts`: scoped read/priority.
- `scripts/credentials.ts`, `scripts/bybit-oauth.ts`, `src/lib/bybit-oauth.ts`: new
  encrypted writes, status/clear/protect; Bybit AI sub-account keys remain ordinary API pairs.
- `test/credential-vault.ts`, `credential-keychain.ts`, `credential-host.ts`, shared public
  vector fixture and test-only vault helper; adapt existing OAuth/defaults and installed
  operator smoke to their own protected mounts. Package unit script registers new tests.
- Packaged bilingual storage guide and README links; this design and build/evidence report.

Verify Gate: TS source/test typecheck, lint/format, real build/full app unit and packed
operator smoke. Cross-language shared vectors are checked independently by Python;
normal Host verifies encrypted reads and unchanged managed OAuth priority. Real CLI
concurrent writes, SIGKILL lease recovery, byte-preserving failed/idempotent migration,
tamper/scope/key/path/alias rejection and absent destination suffix are required.
OS protocol tests substitute only the system subprocess boundary in disposable processes;
actual crypto/files/CLI paths run. No automated local test reads real login Keychain.
Real platform Keychain behavior and official DSH browser/package acceptance remain
separate coordinator/independent-review gates, not inferred from mocked coverage.
