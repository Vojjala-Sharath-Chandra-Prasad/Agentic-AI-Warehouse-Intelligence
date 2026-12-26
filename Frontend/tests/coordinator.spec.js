import { expect, test } from '@playwright/test'

function continueTestRequest(route) {
  const origin = new URL(route.request().url()).origin
  return origin === 'http://127.0.0.1:8001' ? route.continue() : route.abort()
}

test.beforeEach(async ({ context }) => {
  await context.route('**/api/v1/**', continueTestRequest)
})

test('Signed-out user cannot access Coordinator Analysis directly', async ({ page }) => {
  await page.goto('/company/location-planning/analysis')
  await expect(page).toHaveURL(/\/login$/)
})

test('Coordinator Analysis fails closed on malformed API payloads without fake AI explanations', async ({ page }) => {
  await page.route('**/auth/me', route => route.fulfill({
    json: {
      user: { id: 2, full_name: 'Co Lead', username: 'co', email: 'co.test@gmail.com', phone: null, role: 'company', is_active: true },
      expires_at: null,
    },
  }))
  await page.route('**/company/planning-requests', route => route.fulfill({
    json: {
      centres: {},
      facilities: [],
      inventory: [],
      proposals: [],
      providers: [{ id: 1, name: 'Provider A' }],
      plans: [],
    },
  }))
  await page.route('**/company/coordinator/runs', route => route.fulfill({
    json: { runs: [{ bad: true }] },
  }))
  await page.goto('/company/location-planning/analysis')
  await expect(page.getByRole('alert')).toContainText('Could not load Coordinator Agent runs')
  await expect(page.getByRole('article', { name: 'AI explanation' })).toHaveCount(0)
})
