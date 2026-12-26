import { defineConfig } from '@playwright/test'
import { env } from 'node:process'

export default defineConfig({
  testDir: './tests',
  workers: 1,
  timeout: 60000,
  expect: { timeout: 8000 },
  reporter: 'list',
  use: {
    actionTimeout: 8000,
    channel: env.BROWSER_CHANNEL || 'chrome',
    baseURL: 'http://127.0.0.1:5174',
  },
  webServer: [
    {
      command: 'uv run --no-cache --no-sync --offline python -m tests.browser_server',
      cwd: '../Backend',
      url: 'http://127.0.0.1:8001/api/v1/health',
    },
    {
      command: 'npm run build -- --config tests/vite.test.js --mode test --outDir node_modules/.auth-test-dist && npm run preview -- --outDir node_modules/.auth-test-dist --host 127.0.0.1 --port 5174 --strictPort',
      env: { VITE_API_BASE_URL: 'http://127.0.0.1:8001/api/v1' },
      url: 'http://127.0.0.1:5174',
    },
  ],
})
