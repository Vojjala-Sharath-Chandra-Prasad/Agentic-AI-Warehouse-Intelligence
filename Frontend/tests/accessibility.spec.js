import { expect, test } from '@playwright/test'

function continueTestRequest(route) {
  const origin = new URL(route.request().url()).origin
  return origin === 'http://127.0.0.1:8001' ? route.continue() : route.abort()
}

test.beforeEach(async ({ context }) => {
  await context.route('**/api/v1/**', continueTestRequest)
})

test('Signed-out user cannot access Accessibility Analysis directly', async ({ page }) => {
  await page.goto('/warehouse/location-planning/accessibility')
  await expect(page).toHaveURL(/\/login$/)
})

test('Accessibility Analysis fails closed on malformed API payloads without client-side straight-line fallback', async ({ page }) => {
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
  await page.route('**/warehouse/accessibility-analysis*', route => route.fulfill({
    json: { status: 'Invalid', layers: {}, sites: [] },
  }))
  await page.goto('/warehouse/location-planning/accessibility')
  await expect(page.getByRole('alert')).toContainText('Could not load accessibility analysis')
  await expect(page.getByRole('region', { name: 'Location comparison' })).toHaveCount(0)
})
