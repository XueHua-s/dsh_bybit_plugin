import { spawn, type ChildProcess } from 'node:child_process'
import { existsSync, readdirSync, watch } from 'node:fs'
import { createRequire } from 'node:module'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
const nx = createRequire(import.meta.url).resolve('nx/bin/nx.js')
const packages = join(root, 'packages/ts')
const projects = [
  join(root, 'apps/dsh-plugin'),
  ...readdirSync(packages, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => join(packages, entry.name)),
]
const projectConfig = new Set([
  'package.json',
  'project.json',
  'tsconfig.json',
  'tsconfig.build.json',
  'tsdown.config.ts',
])
const workspaceConfig = new Set([
  'package.json',
  'pnpm-lock.yaml',
  'pnpm-workspace.yaml',
  'nx.json',
  'tsconfig.base.json',
])
const watchers = new AbortController()
let build: ChildProcess | undefined
let timer: ReturnType<typeof setTimeout> | undefined
let pending = false

function stop(code: number): void {
  watchers.abort()
  clearTimeout(timer)
  build?.kill('SIGTERM')
  process.exitCode = code
}

function schedule(): void {
  if (watchers.signal.aborted) return
  pending = true
  clearTimeout(timer)
  if (build === undefined) timer = setTimeout(buildBundle, 120)
}

function buildBundle(): void {
  pending = false
  build = spawn(process.execPath, [nx, 'run', '@bybit-quant/dsh-plugin:build', ...process.argv.slice(2)], {
    cwd: root,
    stdio: 'inherit',
  })
  build.once('error', () => {
    console.error('[dev] Unable to start the Nx Bundle build.')
    stop(1)
  })
  build.once('close', () => {
    build = undefined
    if (pending) schedule()
  })
}

function watchSource(path: string, config?: Set<string>): void {
  watch(path, { recursive: config === undefined, signal: watchers.signal }, (_event, file) => {
    if (file === null || config === undefined || config.has(file)) schedule()
  }).on('error', () => {
    console.error('[dev] Unable to watch the workspace.')
    stop(1)
  })
}

process.once('SIGINT', () => stop(130))
process.once('SIGTERM', () => stop(143))

watchSource(root, workspaceConfig)
for (const project of projects) {
  const src = join(project, 'src')
  if (!existsSync(src)) continue
  watchSource(project, projectConfig)
  watchSource(src)
}
console.log('[dev] Watching DSH Bundle and TypeScript package sources.')
buildBundle()
