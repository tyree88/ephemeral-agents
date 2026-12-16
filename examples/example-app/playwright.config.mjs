import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './test', testMatch: '**/*.spec.mjs', workers: 1,
  use: { baseURL: 'http://127.0.0.1:3111', channel: process.env.CHROME_CHANNEL },
  webServer: {
    command: 'node test/server.mjs',
    gracefulShutdown: { signal: 'SIGTERM', timeout: 15000 },
    env: { PORT: '3111', NEXT_TELEMETRY_DISABLED: '1' },
    url: 'http://127.0.0.1:3111', timeout: 60000,
  },
})
