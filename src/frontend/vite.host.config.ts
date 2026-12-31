// Host-side dev config. NOT for the compose stack.
//
// `node_modules/` in this checkout is root-owned (it was installed by a container), so Vite cannot write
// its dependency cache to the default `node_modules/.vite`. This file points the cache at a writable
// directory and keeps every other setting from vite.config.ts. Run with:
//   VITE_API_PROXY=http://127.0.0.1:8000 npx vite --config vite.host.config.ts
import { defineConfig, mergeConfig } from 'vite'
import base from './vite.config'

export default mergeConfig(
  base,
  defineConfig({
    cacheDir: '/tmp/crypto-signal-vite-cache',
    server: { host: '127.0.0.1', port: 5173 },
  }),
)
