import { readFile } from 'node:fs/promises'
import { Buffer } from 'node:buffer'
import { expect, test } from '@playwright/test'
import { inspectAccessibility } from './accessibility'
import { inspectCostEvaluation } from './costEvaluation'

const recordsBody = page => page.getByRole('region', { name: /records$/ }).locator('tbody')
const datasetTab = (page, name) => page.getByRole('navigation', { name: 'Data Management datasets' }).getByRole('link', { name, exact: true })

export async function inspectDataManagement(page) {
  // 1. Geographic Data + Google Map + GeoJSON upload
  await page.getByRole('link', { name: 'Geographic Data', exact: true }).click()
  await expect(page).toHaveURL('/dashboard/warehouse/data-geographic')
  await expect(page.getByLabel('Geographical data Google Map')).toBeVisible()
  await expect(page.getByRole('button', { name: /Geographic & Candidates/ })).toBeVisible()

  await page.screenshot({ path: test.info().outputPath('geography.png'), fullPage: true })
  // Invalid file extension validation error
  await page.getByLabel('Browse file for Geographic Data').setInputFiles({
    name: 'invalid.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('not valid'),
  })
  await expect(page.getByRole('alert')).toContainText('Unsupported file format')

  // GeoJSON upload preview + import
  const geojson = {
    type: 'FeatureCollection',
    features: [
      {
        type: 'Feature',
        properties: {
          region_code: 'GEO-E2E-1',
          region_name: 'Sriperumbudur Zone',
          region_type: 'Candidate location',
          city: 'Chennai',
          area_km2: 14.2,
          connectivity_score: 91,
        },
        geometry: {
          type: 'Polygon',
          coordinates: [[[79.9, 12.95], [79.98, 12.95], [79.98, 13.0], [79.9, 13.0], [79.9, 12.95]]],
        },
      },
    ],
  }
  await page.getByLabel('Browse file for Geographic Data').setInputFiles({
    name: 'zones.geojson',
    mimeType: 'application/geo+json',
    buffer: Buffer.from(JSON.stringify(geojson)),
  })
  await expect(page.getByText('Validated · Ready')).toBeVisible()
  await expect(page.getByText('Sriperumbudur Zone')).toBeVisible()
  await page.getByRole('button', { name: /Submit 1 valid record/ }).click()
  await expect(page.getByLabel('Upload history')).toContainText('zones.geojson')
  await expect(recordsBody(page)).toContainText('GEO-E2E-1')

  // Map Feature Inspector via row Map button & layer toggle
  await page.getByRole('button', { name: 'Map' }).first().click()
  await expect(page.getByLabel('Feature information panel')).toContainText('Sriperumbudur Zone')
  await page.getByRole('button', { name: /Population Areas/ }).click()
  await expect(page.getByRole('button', { name: /Population Areas/ })).toHaveAttribute('aria-pressed', 'false')

  // Keep the map and planning agents covered using the shared import API.
  const dialog = page.getByRole('dialog')
  await expect(page.getByRole('navigation', { name: 'Data Management datasets' }).getByRole('link')).toHaveCount(5)
  const base = 'http://127.0.0.1:8001/api/v1/warehouse/data/'
  const inputs = {
    customers: [{ customer_id: 'CUST-1', customer_name: 'Apex Mart', customer_location: 'Chennai', order_frequency: 20 }],
    population: [{ area_name: 'Ambattur Zone', city: 'Chennai', population: 460000, density_per_km2: 9100, latitude: 13.1143, longitude: 80.1548 }],
    roads: [
      {
        road_name: 'NH-44', road_type: 'National Highway', corridor: 'Hyderabad - Bengaluru', city: 'Hyderabad', lanes: 6, freight_access_score: 90,
        start_lat: 17.385, start_lon: 78.4867, end_lat: 12.9716, end_lon: 77.5946
      },
      {
        road_name: 'SH-58', road_type: 'State Highway', corridor: 'Kanchipuram Feeder', city: 'Kanchipuram', lanes: 2, freight_access_score: 65,
        start_lat: 12.9165, start_lon: 79.1325, end_lat: 12.8342, end_lon: 79.7036
      },
    ],
  }
  const preview = await page.request.post(base + 'products/preview', {
    multipart: {
      file: {
        name: 'products.xlsx', mimeType: 'application/octet-stream',
        buffer: await readFile(new URL('./fixtures/product-import-example.xlsx', import.meta.url))
      })
  expect(preview.ok()).toBeTruthy()
  inputs.products = (await preview.json()).rows.map(row => row.data)
  expect(inputs.products).toHaveLength(7)
  for (const [key, rows] of Object.entries(inputs)) {
    const response = await page.request.post(base + key + '/import', {
      data: { filename: key + '.csv', size: JSON.stringify(rows).length, rows },
    })
    expect(response.status(), key).toBe(201)
  }

  // 3. Order History, Land & Warehouse columns, and error handling
  await datasetTab(page, 'Order History').click()
  await page.getByRole('button', { name: 'Add record' }).click()
  await page.getByRole('dialog').getByLabel('Order ID').fill('ORD-7001')
  await page.getByRole('dialog').getByLabel('Customer ID').fill('CUST-1')
  await page.getByRole('dialog').getByLabel('Customer location').fill('Chennai')
  await page.getByRole('dialog').getByLabel('Product').fill('Pallet Wrap')
  await page.getByRole('dialog').getByLabel('Quantity').fill('50')
  await page.getByRole('dialog').getByLabel('Order date').fill('2026-12-12')
  await page.getByRole('dialog').getByLabel('Delivery location').fill('Bengaluru')
  await page.getByRole('dialog').getByRole('button', { name: 'Save record' }).click()
  await expect(page.getByRole('columnheader', { name: 'Order ID' })).toBeVisible()
  await expect(page.getByRole('columnheader', { name: 'Delivery Location' })).toBeVisible()
  await expect(recordsBody(page)).toContainText('ORD-7001')

  await datasetTab(page, 'Land and Rental Cost Data').click()
  await page.getByRole('button', { name: 'Add record' }).click()
  await page.getByRole('dialog').getByLabel('Site code').fill('LND-901')
  await page.getByRole('dialog').getByLabel('Land location').fill('Oragadam Park')
  await page.getByRole('dialog').getByLabel('City').fill('Chennai')
  await page.getByRole('dialog').getByLabel('Available area (m²)').fill('5000')
  await page.getByRole('dialog').getByLabel('Land cost (INR / m²)').fill('12000')
  await page.getByRole('dialog').getByLabel('Rental cost (INR / m² / month)').fill('250')
  await page.getByRole('dialog').getByRole('button', { name: 'Save record' }).click()
  await expect(page.getByRole('columnheader', { name: 'Land Cost (/m²)' })).toBeVisible()
  await expect(page.getByRole('columnheader', { name: 'Rental Cost (/m²/mo)' })).toBeVisible()
  await expect(recordsBody(page)).toContainText('Oragadam Park')

  await datasetTab(page, 'Warehouse Data').click()
  await expect(recordsBody(page)).toContainText('Avenstra warehouse')
  await expect(page.getByRole('columnheader', { name: 'Warehouse Status' })).toBeVisible()

  // Simulate API outage error handling
  await page.route('**/warehouse/data/orders', route => route.abort(), { times: 1 })
  await datasetTab(page, 'Order History').click()
  await expect(page.getByRole('alert')).toContainText('Could not load dataset')

  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByRole('alert')).toHaveCount(0)
  const upload = page.getByLabel('Browse file for Order History')
  await upload.setInputFiles({ name: 'bad.xlsx', mimeType: 'application/octet-stream', buffer: Buffer.from('invalid') })
  await expect(page.getByRole('alert')).toContainText('Could not parse')
  const rows = Array.from({ length: 21 }, (_, i) => 'LABEL-' + i + ',CUST-1,Chennai,Labels,5,2025-10-01,Chennai,Cancelled')
  const headers = 'order_id,customer_id,customer_location,product,quantity,order_date,delivery_location,status'
  const sample = records => ({ name: 'labels.csv', mimeType: 'text/csv', buffer: Buffer.from([headers, ...records].join('\n')) })
  await upload.setInputFiles(sample(rows))
  await page.getByRole('button', { name: 'Next preview' }).click()
  await expect(page.getByRole('table', { name: 'Upload preview' })).toContainText('LABEL-20')
  await page.getByRole('button', { name: 'Clear upload' }).click()
  await expect(page.getByRole('table', { name: 'Upload preview' })).toHaveCount(0)
  await upload.setInputFiles(sample([...rows.slice(0, 6), 'BAD,,,,,,,']))
  await expect(page.getByText('Validation errors')).toBeVisible()
  await expect(page.getByLabel('File upload progress')).toHaveAttribute('aria-valuenow', '100')
  await page.getByRole('button', { name: 'Submit 6 valid records' }).click()
  await expect(recordsBody(page).locator('tr')).toHaveCount(7)
  await page.getByLabel('Search Order History').fill('LABEL-')
  await expect(recordsBody(page).locator('tr')).toHaveCount(6)
  await page.getByLabel('Search Order History').clear()
  await page.getByLabel('All order statuses').selectOption('Cancelled')
  await expect(recordsBody(page).locator('tr')).toHaveCount(6)
  await page.getByLabel('All order statuses').selectOption('')
  await page.getByLabel('Rows per page').selectOption('5')
  await page.getByRole('button', { name: 'Next', exact: true }).click()
  await expect(recordsBody(page).locator('tr')).toHaveCount(2)
  await page.getByRole('button', { name: 'Order ID', exact: true }).click()
  for (const format of ['CSV', 'JSON']) {
    const download = page.waitForEvent('download')
    await page.getByRole('button', { name: 'Export ' + format }).click()
    expect((await download).suggestedFilename()).toBe('orders-records.' + format.toLowerCase())
  }
  await page.reload()
  await expect(page.getByLabel('Upload history')).toContainText('labels.csv')
  await expect(recordsBody(page).locator('tr')).toHaveCount(7)
  await datasetTab(page, 'Inventory Data').click()
  await page.locator('.dm-drop').evaluate(element => {
    const transfer = new DataTransfer()
    transfer.items.add(new File(['name,warehouse,quantity,reorder\nPallet covers,Avenstra warehouse,40,12'], 'stock.csv', { type: 'text/csv' }))
    element.dispatchEvent(new DragEvent('drop', { bubbles: true, dataTransfer: transfer }))
  })
  await page.getByRole('button', { name: /Submit 1 valid record/ }).click()
  await expect(recordsBody(page)).toContainText('Pallet covers')
  await page.getByRole('button', { name: 'Edit Pallet covers' }).click()
  await dialog.getByLabel('Quantity on hand').fill('88')
  await dialog.getByRole('button', { name: 'Save changes' }).click()
  await expect(dialog).not.toBeVisible()
  await expect(recordsBody(page)).toContainText('88')
  await page.getByRole('button', { name: 'Delete Pallet covers' }).click()
  await dialog.getByRole('button', { name: 'Delete record' }).click()
  await expect(recordsBody(page)).not.toContainText('Pallet covers')

  await datasetTab(page, 'Geographic Data').click()
  await expect(page.locator('.gm-vector').first()).toBeVisible()
  const inspector = page.getByLabel('Inspect map feature')
  for (const text of ['NH-44', 'Apex Mart', 'Ambattur Zone', 'Sriperumbudur Zone']) {
    const value = await inspector.locator('option').filter({ hasText: text }).getAttribute('value')
    await inspector.selectOption(value)
    await expect(page.locator('.dm-info-panel dl')).toContainText(text)
  }
  await page.getByRole('button', { name: 'Edit GEO-E2E-1' }).click()
  await dialog.getByLabel('Notes').fill('Verified boundary')
  await dialog.getByRole('button', { name: 'Save changes' }).click()
  await expect(dialog).not.toBeVisible()
  await page.getByRole('button', { name: 'View details for GEO-E2E-1' }).click()
  await expect(dialog.locator('pre')).toContainText('Polygon')
  await dialog.getByRole('button', { name: 'Done' }).click()
  await page.getByRole('button', { name: 'Map', exact: true }).click()
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: test.info().outputPath('map-loaded.png'), fullPage: true })

  // Responsive check across remaining pages at mobile width
  await page.setViewportSize({ width: 320, height: 700 })
  for (const label of ['Order History', 'Land and Rental Cost Data', 'Warehouse Data', 'Inventory Data', 'Geographic Data']) {
    await page.getByLabel('Open navigation').click()
    await page.locator('.sidebar').getByRole('link', { name: label, exact: true }).click()
    await expect(page.getByRole('heading', { level: 1, name: label })).toBeVisible()
    await expect(page.getByRole('region', { name: /records$/ })).toBeVisible()
    await expect.poll(() => page.evaluate(() => document.body.scrollWidth <= window.innerWidth)).toBe(true)
    if (label === 'Order History') await page.screenshot({ path: test.info().outputPath('mobile-data.png'), fullPage: true })
  }
  await page.setViewportSize({ width: 1280, height: 820 })
  await page.getByRole('link', { name: 'Location Planning', exact: true }).click()
  await page.getByRole('link', { name: 'Population Analysis' }).click()
  await expect(page).toHaveURL('/warehouse/location-planning/population')
  await expect(page.locator('.pa-mode')).toContainText('Workspace data')
  await expect(page.locator('.pa-comparison tbody')).toContainText('Ambattur Zone')
  await expect(page.locator('.pa-comparison tbody')).toContainText('Unscored')
  await expect(page.locator('.pa-pin[title="Sriperumbudur Zone"]')).toBeVisible()
  await expect(page.locator('.pa-map path[stroke-dasharray]').first()).toBeVisible()
  await expect(page.getByRole('img', { name: 'Score unavailable' })).toBeVisible()
  const refreshResponse = page.waitForResponse(response =>
    response.url().endsWith('/warehouse/population-analysis') && response.status() === 200)
  await page.getByLabel('Refresh population').click()
  await refreshResponse
  await expect(page.locator('.pa-score')).toContainText('Ambattur Zone')
  const radius = page.getByLabel('Radius (km)')
  const run = page.getByRole('button', { name: 'Run analysis' })
  for (const invalid of ['', '0', '201', '1.5']) {
    await radius.fill(invalid)
    await run.click()
    await expect(radius).toBeFocused()
    expect(await radius.evaluate(input => input.validity.valid)).toBe(false)
  }
  await page.getByText('How population scores work').click()
  await expect(page.locator('.pa-mode details')).toContainText('75% coverage')
  await radius.fill('1')
  await run.click()
  await expect(page.locator('.pa-history')).toContainText('No coverage')
  await expect(page.locator('.pa-sites')).toContainText('Unscored')
  await radius.fill('50')
  await run.click()
  await expect(page.locator('.pa-history')).toContainText('Completed')
  await expect(page.getByRole('img', { name: 'Score 100 out of 100' })).toBeVisible()
  await expect(page.locator('.pa-sites')).toContainText('Sriperumbudur Zone')
  await page.reload()
  await expect(page.locator('.pa-run')).toHaveCount(2)
  await expect(radius).toHaveValue('50')
  await expect(page.getByRole('img', { name: 'Score 100 out of 100' })).toBeVisible()
  await page.getByRole('link', { name: 'Manage candidate locations' }).click()
  await expect(page).toHaveURL('/dashboard/warehouse/data-geographic')
  await expect(recordsBody(page)).toContainText('Sriperumbudur Zone')
  await page.getByLabel('Search pages').fill('population analysis')
  await page.locator('.nav-search').getByRole('link', { name: 'Population Analysis' }).click()
  await expect(page.getByRole('link', { name: 'Manage population data' })).toHaveCount(0)
  const crumbs = page.getByRole('navigation', { name: 'Breadcrumb' })
  await crumbs.getByRole('link', { name: 'Location Planning' }).click()
  await expect(page).toHaveURL('/dashboard/warehouse/planning')
  await expect(page.getByLabel('Candidate city')).toBeVisible()
  await page.getByLabel('Search pages').fill('population analysis')
  await page.locator('.nav-search').getByRole('link', { name: 'Population Analysis' }).click()
  await expect(page.locator('.pa-mode')).toContainText('Workspace data')
  await crumbs.getByRole('link', { name: 'Warehouse dashboard' }).click()
  await expect(page).toHaveURL('/dashboard/warehouse')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Warehouse Dashboard')
  await inspectAccessibility(page)
  await inspectCostEvaluation(page)
  await page.goto('/dashboard/warehouse')
}
