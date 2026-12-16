import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './test', testMatch: '**/*.spec.mjs', workers: 1,
  use: { baseURL: 'http://127.0.0.1:3111', channel: process.env.CHROME_CHANNEL },
  webServer: {
    command: 'node server.mjs --dev',
    env: { PORT: '3111', NEXT_TELEMETRY_DISABLED: '1' },
    url: 'http://127.0.0.1:3111', timeout: 60000,
  },
})
