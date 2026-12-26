import { expect, test } from '@playwright/test'

const path = '/warehouse/location-planning/cost'
const endpoint = '/api/v1/warehouse/cost-evaluation'

export async function inspectCostEvaluation(page) {
  const errors = []
  function track(msg) {
    if (msg.type() === 'error' && !msg.location().url.includes('/geo/tiles/')) {
      errors.push(msg.text())
    }
  }
  page.on('console', track)

  // Add a second Land & Rental Cost record for Madurai so both Chennai & Madurai candidates evaluate
  await page.getByRole('link', { name: 'Land and Rental Cost Data', exact: true }).click()
  await page.getByRole('button', { name: 'Add record' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Site code').fill('LND-902')
  await dialog.getByLabel('Land location').fill('Kappalur Logistics Park')
  await dialog.getByLabel('City').fill('Madurai')
  await dialog.getByLabel('Available area (m²)').fill('12000')
  await dialog.getByLabel('Land cost (INR / m²)').fill('6500')
  await dialog.getByLabel('Rental cost (INR / m² / month)').fill('140')
  await dialog.getByLabel('Zoning').selectOption('Logistics Park')
  await dialog.getByRole('button', { name: 'Save record' }).click()
  await expect(dialog).not.toBeVisible()

  const firstLoad = page.waitForResponse(r => r.url().includes(endpoint) && r.ok())
  await page.getByRole('link', { name: 'Cost & Location Evaluation' }).click()
  await expect(page).toHaveURL(path)
  const data = await (await firstLoad).json()
  expect(data.status).toBe('Ready')
  expect(data.currency).toBe('INR')
  expect(data.sites.length).toBe(2)

  // KPI cards (Average land cost, Average rental cost, Lowest-cost location, Highest-suitability location)
  await expect(page.getByRole('heading', { level: 1, name: 'Cost & Location Evaluation' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Average land cost' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Average rental cost' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Lowest-cost location' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Highest-suitability location' })).toBeVisible()
  await expect(page.locator('.wh-stats')).toContainText('₹')

  // All 4 Recharts visualizations
  for (const chartName of [
    'Land cost comparison',
    'Rental cost comparison',
    'Establishment cost',
    'Operating cost comparison',
  ]) {
    await expect(page.getByRole('region', { name: chartName }).locator('.recharts-bar-rectangle').first()).toBeVisible()
  }

  // Side-by-side comparison cards + remove/clear/re-select
  const side = page.getByRole('region', { name: 'Side by side comparison' })
  await expect(side.locator('.ce-compare-card')).toHaveCount(2)
  await side.getByRole('button', { name: /Remove .* from comparison/ }).first().click()
  await expect(side.locator('.ce-compare-card')).toHaveCount(1)
  await side.getByRole('button', { name: 'Clear selection' }).click()
  await expect(side.locator('.ce-compare-card')).toHaveCount(0)

  const table = page.getByRole('region', { name: 'Cost comparison', exact: true })
  await table.getByLabel('Compare Madurai South Site').check()
  await table.getByLabel('Compare Sriperumbudur Zone').check()
  await expect(side.locator('.ce-compare-card')).toHaveCount(2)

  // Comparison table columns & selecting candidate updates Location evaluation panel
  for (const col of [
    'Candidate location',
    'Land price',
    'Rental cost',
    'Estimated establishment cost',
    'Estimated operating cost',
    'Suitability score',
    'Evaluation status',
  ]) {
    await expect(table.getByRole('columnheader', { name: col })).toBeVisible()
  }

  await table.getByRole('button', { name: /Sriperumbudur Zone/ }).click()
  const details = page.getByLabel('Location evaluation details')
  await expect(details).toContainText('Sriperumbudur Zone')
  await expect(details).toContainText('Land availability')
  await expect(details).toContainText('Land area')
  await expect(details).toContainText('Cost score')
  await expect(details).toContainText('Evaluation status')

  // Search (match + no-match empty state), status filter, all 7 column sorts
  await table.getByLabel('Search cost comparison').fill('Madurai')
  await expect(table.locator('tbody tr')).toHaveCount(1)
  await table.getByLabel('Search cost comparison').fill('NoSuchSiteXYZ')
  await expect(table).toContainText('No matching candidate locations.')
  await table.getByLabel('Search cost comparison').clear()
  const firstStatus = await table.locator('tbody tr').first().locator('td').last().innerText()
  await table.getByLabel('Filter by evaluation status').selectOption(firstStatus.trim())
  await expect(table.locator('tbody tr')).not.toHaveCount(0)
  await table.getByLabel('Filter by evaluation status').selectOption('')
  await expect(table.locator('tbody tr')).toHaveCount(2)

  for (const colBtn of [
    'Candidate location',
    'Land price',
    'Rental cost',
    'Estimated establishment cost',
    'Estimated operating cost',
    'Suitability score',
    'Evaluation status',
  ]) {
    await table.getByRole('button', { name: colBtn, exact: true }).click()
  }

  // Change target warehouse area -> updates API calculations (Chennai 5000 m² -> Limited area / Constrained)
  const areaReq = page.waitForResponse(r => r.url().includes(endpoint + '?target_area_m2=10000') && r.ok())
  await page.getByLabel('Target warehouse area').selectOption('10000')
  expect((await (await areaReq).json()).target_area_m2).toBe(10000)
  await expect(table).toContainText('Constrained')

  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: test.info?.().outputPath?.('cost-evaluation.png') || 'test-results/cost-evaluation.png', fullPage: true })

  // Responsive checks at 768, 375, 320
  for (const width of [768, 375, 320]) {
    await page.setViewportSize({ width, height: 820 })
    await expect.poll(() => page.evaluate(() => document.body.scrollWidth <= window.innerWidth)).toBe(true)
  }
  await page.setViewportSize({ width: 1280, height: 820 })

  // Malformed payload alert & retry recovery
  await page.route('**/warehouse/cost-evaluation*', route => route.fulfill({ json: {} }), { times: 1 })
  await page.getByLabel('Refresh cost evaluation').click()
  await expect(page.getByRole('alert')).toContainText('Could not load cost evaluation')
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(table.locator('tbody tr')).toHaveCount(2)

  // Header links, all breadcrumbs, Planning CTA & page search navigation
  await page.getByRole('link', { name: 'Land & rental data', exact: true }).click()
  await expect(page).toHaveURL('/dashboard/warehouse/data-land')
  await page.goBack()
  await expect(page).toHaveURL(path)

  await page.getByRole('link', { name: 'Candidate sites', exact: true }).click()
  await expect(page).toHaveURL('/dashboard/warehouse/data-geographic')
  await page.goBack()
  await expect(page).toHaveURL(path)

  await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Location Planning' }).click()
  await expect(page).toHaveURL('/dashboard/warehouse/planning')
  await page.getByRole('link', { name: 'Cost & Location Evaluation' }).click()
  await expect(page).toHaveURL(path)

  await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Warehouse dashboard' }).click()
  await expect(page).toHaveURL('/dashboard/warehouse')
  await page.getByLabel('Search pages').fill('cost')
  await page.locator('.nav-search').getByRole('link', { name: /Cost & Location Evaluation/ }).click()
  await expect(page).toHaveURL(path)

  page.off('console', track)
  expect(errors).toEqual([])
}
