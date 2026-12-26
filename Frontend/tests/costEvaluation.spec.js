import { expect, test } from '@playwright/test'

function continueTestRequest(route) {
  const origin = new URL(route.request().url()).origin
  return origin === 'http://127.0.0.1:8001' ? route.continue() : route.abort()
}

test.beforeEach(async ({ context }) => {
  await context.route('**/api/v1/**', continueTestRequest)
})

test('Signed-out user cannot access Cost Evaluation directly', async ({ page }) => {
  await page.goto('/warehouse/location-planning/cost')
  await expect(page).toHaveURL(/\/login$/)
})

test('Cost Evaluation fails closed on malformed API payloads without client-side scoring fallback', async ({ page }) => {
  await page.route('**/auth/me', route => route.fulfill({
    json: {
      user: { id: 1, full_name: 'Admin', username: 'admin', email: 'a.test@gmail.com', phone: null, role: 'warehouse', is_active: true },
      expires_at: null,
    },
  }))
  await page.route('**/warehouse/dashboard', route => route.fulfill({
    json: {
      facilities: [], plans: [], inventory: [], suppliers: [], orders: [], movement: [], activity: [], centres: {},
    },
  }))
  await page.route('**/warehouse/cost-evaluation*', route => route.fulfill({
    json: { status: 'Invalid', summary: {}, sites: [] },
  }))
  await page.goto('/warehouse/location-planning/cost')
  await expect(page.getByRole('alert')).toContainText('Could not load cost evaluation')
  await expect(page.getByRole('region', { name: 'Cost comparison', exact: true })).toHaveCount(0)
})
