import { expect, test } from '@playwright/test'

const path = '/warehouse/location-planning/accessibility'
const endpoint = '/api/v1/warehouse/accessibility-analysis'

export async function inspectAccessibility(page) {
  const errors = []
  function track(msg) {
    if (msg.type() === 'error' && !msg.location().url.includes('/geo/tiles/')) {
      errors.push(msg.text())
    }
  }
  page.on('console', track)

  // The road network is supplied by the shared planning import in inspectDataManagement.
  const dialog = page.getByRole('dialog')
  await page.getByRole('link', { name: 'Geographic Data', exact: true }).click()
  await page.getByRole('button', { name: 'Add record' }).click()
  await dialog.getByLabel('Region code').fill('CAND-MDU')
  await dialog.getByLabel('Region / candidate name').fill('Madurai South Site')
  await dialog.getByLabel('Region type').selectOption('Candidate location')
  await dialog.getByLabel('City').fill('Madurai')
  await dialog.getByLabel('Latitude').fill('9.9252')
  await dialog.getByLabel('Longitude').fill('78.1198')
  await dialog.getByRole('button', { name: 'Save record' }).click()
  await expect(dialog).not.toBeVisible()

  await page.getByRole('link', { name: 'Location Planning', exact: true }).click()
  const firstLoad = page.waitForResponse(r => r.url().includes(endpoint) && r.ok())
  await page.getByRole('link', { name: 'Accessibility Analysis' }).click()
  await expect(page).toHaveURL(path)
  const data = await (await firstLoad).json()
  expect(data.status).toBe('Ready')
  expect(data.sites.length).toBe(2)

  // KPI cards & charts
  await expect(page.getByRole('heading', { level: 1, name: 'Accessibility Analysis' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Top accessibility score' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Average road distance' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Average travel time' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Customer region coverage' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Distance analysis' }).locator('.recharts-bar-rectangle').first()).toBeVisible()
  await expect(page.getByRole('region', { name: 'Travel time analysis' }).locator('.recharts-bar-rectangle').first()).toBeVisible()

  // Google Maps layers, distinct major vs secondary styling, legend, zoom, marker popup, Fit all
  const map = page.getByRole('region', { name: 'Road network accessibility map' })
  await expect(map.locator('[data-testid="gm-polyline"][stroke="#1d4ed8"]').first()).toBeVisible()
  await expect(map.locator('[data-testid="gm-polyline"][stroke="#0e7490"]').first()).toBeVisible()
  await expect(map.getByLabel('Map marker legend')).toContainText('Recommended warehouse location')

  // Test toggling every layer button on/off cleanly
  for (const [btnName, selector] of [
    [/Secondary roads/, '[data-testid="gm-polyline"][stroke="#0e7490"]'],
    [/Major highways/, '[data-testid="gm-polyline"][stroke="#1d4ed8"]'],
    [/Selected routes/, '[data-testid="gm-polyline"][stroke="#16a34a"], [data-testid="gm-polyline"][stroke="#d97706"]'],
    [/Candidates/, '[data-testid="gm-marker"]'],
  ]) {
    const btn = page.getByRole('button', { name: btnName })
    await btn.click()
    await expect(btn).toHaveAttribute('aria-pressed', 'false')
    await expect(map.locator(selector)).toHaveCount(0)
    await btn.click()
    await expect(btn).toHaveAttribute('aria-pressed', 'true')
  }

  // Fit bounds & marker InfoWindow selection
  await page.getByRole('button', { name: 'Fit all' }).click()
  await map.locator('[data-testid="gm-marker"]').first().click()
  await expect(map.locator('.gm-mock-infowindow')).toBeVisible()
  await page.getByRole('button', { name: 'Fit bounds' }).click()

  // Location comparison table columns & candidate selection
  const table = page.getByRole('region', { name: 'Location comparison' })
  for (const col of ['Candidate location', 'Nearest highway', 'Distance', 'Estimated travel time', 'Accessibility score', 'Status']) {
    await expect(table.getByRole('columnheader', { name: col })).toBeVisible()
  }
  await table.getByRole('button', { name: /Madurai South Site/ }).click()
  await expect(page.getByLabel('Candidate location details')).toContainText('Madurai South Site')
  await expect(page.getByLabel('Candidate location details')).toContainText('Customer region routes')

  // Search, status filter, sorting, and travel time threshold
  await table.getByLabel('Search candidate locations').fill('Madurai')
  await expect(table.locator('tbody tr')).toHaveCount(1)
  await table.getByLabel('Search candidate locations').clear()

  const firstStatus = await table.locator('tbody tr td').last().innerText()
  await table.getByLabel('Filter by accessibility status').selectOption(firstStatus.trim())
  await expect(table.locator('tbody tr')).not.toHaveCount(0)
  await table.getByLabel('Filter by accessibility status').selectOption('')
  await expect(table.locator('tbody tr')).toHaveCount(2)

  for (const colBtn of ['Candidate location', 'Nearest highway', 'Distance', 'Estimated travel time', 'Accessibility score', 'Status']) {
    await table.getByRole('button', { name: colBtn, exact: true }).click()
  }

  const threshReq = page.waitForResponse(r => r.url().includes(endpoint + '?max_time_min=60') && r.ok())
  await page.getByLabel('Max travel time threshold').selectOption('60')
  expect((await (await threshReq).json()).max_time_min).toBe(60)
  await expect(page.getByLabel('Candidate location details')).toContainText('60 min')

  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: test.info?.().outputPath?.('accessibility.png') || 'test-results/accessibility-check.png', fullPage: true })

  // Responsive checks at 768, 375, 320
  for (const width of [768, 375, 320]) {
    await page.setViewportSize({ width, height: 820 })
    await expect.poll(() => page.evaluate(() => document.body.scrollWidth <= window.innerWidth)).toBe(true)
  }
  await page.setViewportSize({ width: 1280, height: 820 })

  // Simulated malformed API error & retry
  await page.route('**/warehouse/accessibility-analysis*', route => route.fulfill({ json: {} }), { times: 1 })
  await page.getByLabel('Refresh accessibility').click()
  await expect(page.getByRole('alert')).toContainText('Could not load accessibility analysis')
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(table.locator('tbody tr')).toHaveCount(2)

  await expect(page.getByRole('link', { name: /^(Customer data|Road data)$/i })).toHaveCount(0)
  await page.getByRole('link', { name: 'Candidate sites', exact: true }).click()
  await expect(page).toHaveURL('/dashboard/warehouse/data-geographic')
  await page.goBack()
  await expect(page).toHaveURL(path)

  await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Warehouse dashboard' }).click()
  await expect(page).toHaveURL('/dashboard/warehouse')
  await page.getByLabel('Search pages').fill('accessibility')
  await page.locator('.nav-search').getByRole('link', { name: 'Accessibility Analysis' }).click()
  await expect(page).toHaveURL(path)
  await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Location Planning' }).click()
  await expect(page.getByLabel('Candidate city')).toBeVisible()
  await page.getByRole('link', { name: 'Accessibility Analysis' }).click()
  await expect(page).toHaveURL(path)

  page.off('console', track)
  expect(errors).toEqual([])
}
