/** Synthetic per-test key mount. Never call a real OS credential service in tests. */
import { mkdtempSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { randomBytes } from 'node:crypto'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

export function vaultFixture() {
  const directory = realpathSync(mkdtempSync(join(tmpdir(), 'bq-vault-key-fixture-')))
  const keyFile = join(directory, 'master')
  writeFileSync(keyFile, randomBytes(32).toString('base64') + '\n', { mode: 0o600 })
  return {
    keyFile,
    env: { BYBIT_QUANT_VAULT_KEY_FILE: keyFile },
    close: () => rmSync(directory, { recursive: true, force: true }),
  }
}
