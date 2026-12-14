/** Official Host lifecycle in a disposable SDK profile backed by a loopback registry. */
import { spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'

type Artifact = { archive: string; version: string }
type Input = {
  dsh: string
  home: string
  packageName: string
  artifacts: [Artifact, Artifact, Artifact]
  linkedPackageDirectory: string
  statePaths: string[]
  skillProbe: { names: readonly string[]; provider: string; upgradeMarker: string }
}

export async function smokeHost({
  dsh,
  home,
  packageName,
  artifacts,
  linkedPackageDirectory,
  statePaths,
  skillProbe,
}: Input): Promise<unknown> {
  const payloads = new Map(artifacts.map(({ version, archive }) => [version, readFileSync(archive)]))
  const names = artifacts.map(({ version }) => version)
  const registry = createServer()
  registry.listen(0, '127.0.0.1')
  try {
    await once(registry, 'listening')
    const address = registry.address()
    if (address === null || typeof address === 'string') throw new Error('fixture registry did not bind')
    const baseUrl = `http://127.0.0.1:${address.port}`
    registry.on('request', (request, response) => {
      const path = (request.url ?? '').replace(/%2f/giu, '/')
      if (path !== `/${packageName}`) {
        const version = /^\/tarballs\/([\d.]+)\.tgz$/u.exec(path)?.[1]
        const bytes = version === undefined ? undefined : payloads.get(version)
        if (bytes === undefined) {
          response.writeHead(404).end()
          return
        }
        response.setHeader('content-type', 'application/octet-stream')
        response.end(bytes)
        return
      }
      const versions = Object.fromEntries(
        [...payloads].map(([version, bytes]) => [
          version,
          {
            name: packageName,
            version,
            // The last archive deliberately disagrees with its published metadata.
            dsh: { bundle: { patch: './cordis.patch.yml' } },
            dist: {
              tarball: `${baseUrl}/tarballs/${version}.tgz`,
              integrity: `sha512-${createHash('sha512').update(bytes).digest('base64')}`,
            },
          },
        ]),
      )
      response.setHeader('content-type', 'application/json')
      response.end(JSON.stringify({ name: packageName, 'dist-tags': { latest: artifacts[1].version }, versions }))
    })
    writeFileSync(
      join(home, 'probe-input.json'),
      JSON.stringify({
        packageName,
        registry: baseUrl,
        versions: names,
        local: {
          directory: linkedPackageDirectory,
          original: artifacts[0].archive,
          candidate: artifacts[1].archive,
        },
        statePaths,
        skillProbe,
      }),
    )
    return await bootHost(dsh, home)
  } finally {
    registry.close()
    registry.closeAllConnections()
  }
}

async function bootHost(dsh: string, home: string): Promise<unknown> {
  const patch = join(home, 'probe.patch.yml')
  const fixture = fileURLToPath(new URL('./fixtures/plugin-manager-host-probe.ts', import.meta.url))
  writeFileSync(
    patch,
    [
      '- id: hmr',
      '  disabled: false',
      '- insert:',
      '    - id: bybit-bundle-smoke-probe',
      `      name: ${JSON.stringify(fixture)}`,
      '',
    ].join('\n'),
  )
  const child = spawn(dsh, ['--profile', 'sdk', '--patch', patch], {
    cwd: home,
    env: {
      PATH: process.env.PATH,
      HOME: home,
      DSH_HOME: home,
      DSH_PERMISSION_MODE: 'danger-full-access',
      BYBIT_BUNDLE_SMOKE_HOME: home,
    },
  })
  const completion = once(child, 'close')
  let stdout = ''
  let stderr = ''
  child.stdout.setEncoding('utf8').on('data', (chunk: string) => {
    stdout = (stdout + chunk).slice(-2400)
  })
  child.stderr.setEncoding('utf8').on('data', (chunk: string) => {
    stderr = (stderr + chunk).slice(-2400)
  })
  child.stdin.on('error', () => {
    /* process exit is checked below */
  })
  const result = join(home, 'probe-result.json')
  try {
    const deadline = Date.now() + 90_000
    while (!existsSync(result) && child.exitCode === null && child.signalCode === null && Date.now() < deadline) {
      await Promise.race([completion, delay(100)])
    }
    if (!existsSync(result)) throw new Error(`Host produced no lifecycle receipt: ${stderr.trim()}`)
    const receipt: unknown = JSON.parse(readFileSync(result, 'utf8'))
    if (typeof receipt !== 'object' || receipt === null || !('ok' in receipt) || receipt.ok !== true) {
      throw new Error(`Host lifecycle failed: ${JSON.stringify(receipt)} ${stderr.trim()}`.trim())
    }
    child.stdin.write('{"jsonrpc":"2.0","id":1,"method":"shutdown"}\n')
    const [exit] = await Promise.race([completion, delay(8_000, ['timeout'], { ref: false })])
    if (
      exit !== 0 ||
      !stdout.split('\n').some((line) => {
        try {
          const message = JSON.parse(line) as { id?: number; result?: unknown }
          return message.id === 1 && message.result !== undefined
        } catch {
          return false
        }
      })
    )
      throw new Error(`Host shutdown did not acknowledge and exit cleanly: ${exit}; ${stderr.trim()}`)
    return receipt
  } finally {
    if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL')
    await completion
  }
}
