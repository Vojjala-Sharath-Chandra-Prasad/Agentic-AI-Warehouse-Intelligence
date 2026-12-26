import { Buffer } from 'node:buffer'
import { expect, test } from '@playwright/test'

const path = '/warehouse/location-planning/demand'
const endpoint = '/api/v1/warehouse/demand-forecast'

export async function inspectDemand(page) {
  const errors = []
  function track(message) {
    if (message.type() === 'error' && !message.location().url.includes('/geo/tiles/')) errors.push(message.text())
  }
  await page.goto(path)
  await expect(page).toHaveURL(path)
  await expect(page.locator('.df-message')).toBeVisible()
  await page.getByRole('link', { name: 'Forecast details' }).click()
  await expect(page.locator('.df-model')).toContainText('Insufficient history')
  await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Demand Forecasting' }).click()
  await expect(page.locator('.df-message')).toBeVisible()
  // Order management has been retired from the Warehouse sidebar. Seed only
  // through the authenticated, local rollback API on the dedicated test port.
  async function upload(dataset, rows) {
    const result = await page.request.post('http://127.0.0.1:8001/api/v1/warehouse/data/' + dataset + '/import', {
      data: { filename: 'forecast.csv', size: Buffer.byteLength(JSON.stringify(rows)), rows },
    })
    expect(result.status()).toBe(201)
  }
  await upload('products', [{ sku: 'SKU-PKG-007', product_name: 'Cartons', category: 'Packaging', unit_price_inr: 55 }])
  const formatter = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' })
  const data = Array.from({ length: 56 }, (_, i) => ({
    order_id: 'DF-' + i, customer_id: 'CUST-1', customer_location: 'Chennai',
    product: i % 3 ? 'SKU-PKG-007' : 'Labels', quantity: 30 + i % 7 * 4 + i % 5,
    order_date: formatter.format(new Date(Date.now() - i * 86400000)),
    delivery_location: i % 3 ? 'Chennai' : 'Pune', status: 'Delivered',
  }))
  const areas = ['Delhi','Mumbai','Kochi','Indore','Lucknow','Kolkata','Surat','Jaipur','Patna','Madurai']
  await upload('orders', [...data, ...areas.map((city, i) => ({
    ...data[i], order_id: 'REG-' + i, product: 'Box ' + i, delivery_location: city, quantity: 2,
  }))])
  page.on('console', track)
  const response = page.waitForResponse(r => r.url().includes(endpoint) && r.ok())
  await page.getByLabel('Refresh demand').click()
  const report = await (await response).json()
  expect(report.status).toBe('Ready')
  expect(report.rows.find(row => row.region === 'Chennai').category).toBeTruthy()
  expect(report.future[0].upper).toBeGreaterThan(report.future[0].lower)
  await expect(page.locator('.df-stats strong').nth(1)).toHaveText(new Intl.NumberFormat('en-IN').format(report.predicted))
  const chart = name => page.getByRole('region', { name, exact: true })
  for (const name of ['Historical demand', 'Predicted demand', 'Actual versus predicted']) {
    await expect(chart(name).locator('.recharts-line-curve').first()).toBeVisible()
  }
  await expect(chart('Actual versus predicted').locator('.recharts-line-curve')).toHaveCount(2)
  for (const name of ['Product demand', 'Regional demand comparison']) {
    await expect(chart(name).locator('.recharts-bar-rectangle').first()).toBeVisible()
  }
  await page.screenshot({ path: test.info().outputPath('demand.png'), fullPage: true })
  const product = chart('Product demand by region')
  const regions = chart('Regional demand')
  async function paginate(table) {
    await expect(table.getByRole('button', { name: 'Previous' })).toBeDisabled()
    await table.getByRole('button', { name: 'Next' }).click()
    await expect(table).toContainText('11–')
    await table.getByRole('button', { name: 'Previous' }).click()
    await expect(table).toContainText('1–10')
  }
  await paginate(product)
  await paginate(regions)
  await product.getByRole('searchbox').fill('  LaBeLS  ')
  await expect(product.locator('tbody tr')).toHaveCount(1)
  await expect(product.locator('tbody')).toContainText('Pune')
  await product.getByRole('searchbox').fill('no product')
  await expect(product).toContainText('No matching records')
  await product.getByRole('searchbox').clear()
  await regions.getByRole('searchbox').fill('chennai')
  await expect(regions.locator('tbody')).toContainText('High')
  await expect(regions.locator('tbody')).toContainText('100')
  for (const [label, period] of [['7 days','7d'],['90 days','90d'],['6 months','6m'],['1 year','1y'],['30 days','30d']]) {
    const next = page.waitForResponse(r => r.url().includes(endpoint + '?period=' + period) && r.ok())
    await page.getByRole('button', { name: label, exact: true }).click()
    expect((await (await next).json()).period).toBe(period)
    await expect(page.locator('.df-dates')).toContainText('Ready')
  }
  for (const days of ['90', '30']) {
    await page.getByLabel('Forecast horizon').selectOption(days)
    await expect(page.locator('.df-stats')).toContainText('Units over ' + days + ' days')
  }
  await page.getByRole('link', { name: 'Forecast details' }).click()
  await expect(page).toHaveURL(path + '/details?period=30d&horizon=30')
  await expect(page.locator('.df-model')).toContainText('Weekday seasonal mean')
  await expect(chart('Daily forecast')).toContainText('Lower bound')
  await expect(chart('Predicted demand').locator('.recharts-area-area')).toBeVisible()
  await chart('Daily forecast').getByRole('button', { name: 'Next' }).click()
  await expect(chart('Daily forecast')).toContainText('11–20 of 30')
  await chart('Daily forecast').getByRole('button', { name: 'Previous' }).click()
  await page.reload()
  await expect(chart('Historical comparison')).toContainText('Actual units')
  await paginate(chart('Historical comparison'))
  await page.getByLabel('Forecast horizon').selectOption('7')
  await page.getByRole('button', { name: '7 days', exact: true }).click()
  await expect(chart('Daily forecast').locator('tbody tr')).toHaveCount(7)
  await expect(chart('Daily forecast')).not.toContainText('Lower bound')
  await page.getByRole('button', { name: '30 days', exact: true }).click()
  await page.getByLabel('Forecast horizon').selectOption('30')
  await expect(chart('Daily forecast')).toContainText('of 30')
  for (const width of [768, 375, 320]) {
    await page.setViewportSize({ width, height: 820 })
    await expect.poll(() => page.evaluate(() => document.body.scrollWidth <= innerWidth)).toBe(true)
  }
  await page.getByRole('link', { name: 'Demand dashboard' }).click()
  await expect(page.getByLabel('Forecast horizon')).toHaveValue('30')
  await expect(chart('Predicted demand').locator('.recharts-line-curve')).toBeVisible()
  await expect.poll(() => page.evaluate(() => document.body.scrollWidth <= innerWidth)).toBe(true)
  await page.screenshot({ path: test.info().outputPath('demand-mobile.png'), fullPage: true })
  await page.setViewportSize({ width: 1280, height: 820 })
  await page.goto(path + '?period=bad&horizon=-1')
  await expect(page.getByLabel('Forecast horizon')).toHaveValue('7')
  await expect(page.locator('.df-dates')).toContainText('Ready')
  for (const change of [{ reason: {} }, { forecast_start: '2026-02-31' },
    { training_days: 1 }, { future: report.future.toReversed() },
    { future: report.future.map(row => ({ ...row, upper: -1 })) }]) {
    await page.route('**/warehouse/demand-forecast*', route => route.fulfill({ json: { ...report, ...change } }), { times: 1 })
    await page.getByLabel('Refresh demand').click()
    await expect(page.getByRole('alert')).toContainText('Could not load')
    await page.getByRole('button', { name: 'Retry' }).click()
    await expect(page.locator('.df-dates')).toContainText('Ready')
  }
  await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Warehouse dashboard' }).click()
  await expect(page).toHaveURL('/dashboard/warehouse')
  page.off('console', track)
  expect(errors).toEqual([])
}
