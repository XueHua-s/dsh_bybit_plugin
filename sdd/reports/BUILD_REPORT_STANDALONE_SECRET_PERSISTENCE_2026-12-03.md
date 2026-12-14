# SEC14-01 / Risk reconciliation — TS build report

Date: 2026-12-03. Frozen baseline `87adb34a2c9c3162cdee7fb5046bbd1085179202`.
Implementation only in `$WORKTREE`; parent
coordinates independent review and 1.7.0 release. Original 1.6.0 tree and user data untouched.
Sequential TS execution was explicitly authorized; Python implementation and review are
separate. [Design](../features/DESIGN_STANDALONE_SECRET_PERSISTENCE_2026-12-03.md) and
[machine receipt](evidence/standalone-secret-persistence-2026-12-03.json) record contracts.

## Result and observed regressions

Risk and exchange-book sibling keys now include distinct role plus environment. The
normal registered Client is exercised through real React 19.3.1 reconciliation, scheduled
snapshot polls, manual refresh, failures/recovery and Demo/Testnet/Mainnet changes. The
same test with only the two keys reverted to the old values fails exit 1: a normal Demo
poll produces **two Risk panels** in the actual test host output tree. Fixed Client passes
exit 0 with one panel. This is a reconciliation regression, not static SSR or a fake hook
runner. Browser acceptance remains separately performed by the independent reviewer.

Standalone API pairs (including selected Bybit AI sub-account keys), terminal OAuth
access/refresh tokens, PKCE verifier/state and callback grant records now use the shared
strict AES-256-GCM envelope. The old plaintext write helper only publishes ciphertext
envelopes. Keys are held separately: fixed macOS system Keychain protocol, or explicitly
provisioned protected mounts; Linux/headless is mount-only. No implicit plaintext key
creation, silent fallback from a bad mount, or secret in argv/log/model/file backup.

Legacy records stay readable without initializing a vault. Explicit credentials/OAuth
`protect` validates existing data, verifies a full decrypt round trip and atomically
replaces the unchanged source; repeated protection authenticates and is byte-idempotent.
`status` remains concealed; `clear` preserves environment boundaries. OAuth migration is
per file and may report an error after earlier successful files. Packaged bilingual docs
explain storage setup, partial migration, old-program incompatibility and recovery.

Normal Host signs synthetic read requests from the decrypted fallback. When its key is
unavailable, the Host still loads, chooses managed DSH OAuth or a complete Harness pair
first, and fails fallback signing without issuing a request. Existing managed one-click
OAuth tests pass. No trading/control/approval behavior or product Skills changed.

The final management-action matrix adds 18 groups across legacy/encrypted records:
three credential environments, two OAuth environments, repeated status/protect/clear,
unmarked Testnet key/secret aliases, and the exact candidate-A wrong-environment case.
Both files remain byte-identical when either the pair or token belongs to another
environment; status rejects before output, and clear validates all records before any
deletion and checks each again under its lease. Candidate A remains a historical failure,
not evidence for this corrected source.

## Independent findings applied

The coordinator rejected the first mkdir-based lease because a crash would strand it.
It was replaced with the existing backup architecture's secret-free SQLite
`BEGIN IMMEDIATE` lease, with private path checks, bounded waiting and an in-process
queue. Actual child SIGKILL preserves source bytes and releases the OS lease; the next
ordinary credentials CLI update succeeds. Lease directories are not recursively deleted.

Independent mount-alias review reproduced same-directory custody bypass when a key
used `/tmp/...` and a record used `/private/tmp/...`. Both paths now use the same safe
physical ancestor identity. Bidirectional alias regressions refuse the overlapping mount;
an independent mount still works for an absent destination suffix. Arbitrary user/file
symlinks remain rejected. This change is available for independent recheck.

## Commands and evidence

All commands below actually ran in the isolated new worktree with exit 0:

| Command | Evidence |
| --- | --- |
| `pnpm --filter @bybit-quant/dsh-plugin build` | Final compiled Host/Client and CLI exports |
| `pnpm --filter @bybit-quant/dsh-plugin typecheck` | Strict production TS |
| `pnpm --filter @bybit-quant/dsh-plugin typecheck:tests` | Tests/tooling interfaces |
| `pnpm --filter @bybit-quant/dsh-plugin test:unit` | Complete app suite including new regressions |
| `pnpm --filter @bybit-quant/dsh-plugin bundle:check` | Packed operator credentials/OAuth/backup commands; strict Host import and Skill metadata |
| `pnpm --filter @bybit-quant/dsh-plugin lint` | Exit 0; existing unrelated warnings remain |
| `pnpm exec oxlint` on new credential modules/tests and operator commands | Zero warnings/errors |
| `pnpm exec oxfmt --check` on 21 changed TS files | All formatted |
| `git diff --check` | No whitespace errors |

Raw final logs, hashes, old-key failure and fixed pass are preserved in
`$EVIDENCE_DIR/` and indexed by
the machine receipt. No raw secret output is included. All handwritten files are under
500 lines; the existing Host runtime is 498 lines.

New coverage includes seven real AEAD/filesystem/CLI groups: shared public TS/Python
vectors; wrong purpose/environment/Profile, tamper/encoding/duplicate-key refusal;
encrypted updates/status/clear across three environments; passive legacy reads;
failed/idempotent migration preserving bytes; inaccessible/wrong/symlink/co-located key
mounts; two concurrent real CLI key-half updates; source identity/byte-change rejection;
actual killed lease-holder recovery; OAuth migration/refresh/failed-refresh preservation.
Four real disposable processes exercise the macOS fixed-binary/stdin/no-update/readback
protocol against only a synthetic atomic OS-store boundary. Python independently reads
the shared vectors and seals byte-identical envelopes; its separate report owns those runs.

Initial verification failures were retained as findings rather than passes: the first
React test selected an h2 instead of the real summary, and the Host test initially used
a nonexistent tool/assumed legacy success shape. Tests were corrected to the actual
normal contracts. Early strict-type fixture errors were corrected before the final gate.
The old-key failure is intentional evidence, not counted as a passing baseline.

## Limits and remaining release work

Zero real login-Keychain, private account or order calls. macOS system command protocol
is mocked locally; actual isolated platform custody, official DSH browser/lifecycle,
full repository gates and release remain coordinator/independent-review work. Linux
Secret Service auto initialization is not implemented or claimed. Scope/UID checks,
Mainnet default-off and one-time approvals are preserved. Advisory leases plus source
identity checks do not claim a transaction against arbitrary noncooperative file edits.

TS implementation and targeted/complete app verification are ready for handoff; this
report does not claim installation, production migration, commit, push or release.

Execute o **SDD Handoff by RDD**.
