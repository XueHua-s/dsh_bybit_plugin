import { defineConfig } from 'tsdown'

/**
 * Keep Host modules importable by Node while making Client a single DSH loader script.
 * The DSH client loader injects React at runtime; the client bundle keeps that require call.
 */
export default defineConfig([
  {
    entry: {
      index: 'src/index.ts',
      'lib/*': 'src/lib/**/*.ts',
      'cli/*': 'scripts/{backup,bybit-oauth,credentials,run-research-sandbox}.ts',
    },
    format: 'esm',
    target: 'node22',
    platform: 'node',
    // Private workspace packages must travel inside the linked DSH Bundle.
    deps: {
      alwaysBundle: [
        /^@bybit-quant\//,
        '@rgrove/parse-xml',
        'openapi-fetch',
        'ajv',
        'fast-deep-equal',
        'fast-uri',
        'json-schema-traverse',
        'require-from-string',
      ],
    },
    sourcemap: true,
    clean: true,
    outDir: 'dist',
    outExtensions: () => ({ js: '.js' }),
    dts: true,
  },
  {
    entry: ['src/client.ts'],
    format: 'iife',
    target: 'es2020',
    platform: 'browser',
    outputOptions: { entryFileNames: 'client.js' },
    sourcemap: true,
    clean: false,
    outDir: 'dist',
    outExtensions: () => ({ js: '.js' }),
    dts: false,
  },
])
