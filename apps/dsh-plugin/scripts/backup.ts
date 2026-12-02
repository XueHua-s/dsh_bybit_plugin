#!/usr/bin/env node
import { createBackup, restoreBackup } from '../src/lib/backup.ts'
import { resolve } from 'node:path'

const args = process.argv.slice(2)
const [action, input, output, ...extra] = args[0] === '--' ? args.slice(1) : args
try {
  if (action === 'create' && input && extra.length === 0) {
    console.log(JSON.stringify(await createBackup(resolve(input), output ? resolve(output) : undefined), null, 2))
  } else if (action === 'restore' && input && output === undefined) {
    console.log(JSON.stringify(await restoreBackup(input), null, 2))
  } else {
    console.error('Usage: backup create <state-file> [backup-file] | restore <manifest-file>')
    process.exitCode = 1
  }
} catch (error) {
  // A parser error from a damaged manifest can contain private file contents.
  console.error(
    error instanceof SyntaxError
      ? 'Invalid backup manifest'
      : 'Backup operation failed. Check the paths, file permissions and manifest checksum.',
  )
  process.exitCode = 1
}
