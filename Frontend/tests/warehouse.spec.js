import { expect, test } from '@playwright/test'

test('Warehouse dashboard shows an outage without displaying preview business records', async ({ page }) => {
  await page.route('**/warehouse/dashboard', route => route.abort())
  await page.goto('/tests/warehouse.html')
  await expect(page.getByRole('alert')).toContainText('Could not refresh operations')
  await expect(page.locator('.wh-stats')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Refresh records' })).toBeEnabled()
})
