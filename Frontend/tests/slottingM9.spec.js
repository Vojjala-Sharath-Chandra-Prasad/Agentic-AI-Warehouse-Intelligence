import { randomBytes } from 'node:crypto'
import { expect, test } from '@playwright/test'

function continueTestRequest(route) {
  const origin = new URL(route.request().url()).origin
  return origin === 'http://127.0.0.1:8001' ? route.continue() : route.abort()
}

const pageErrors = new WeakMap()
const consoleErrors = new WeakMap()

test.beforeEach(async ({ context, page }) => {
  const errors = []
  const cErrors = []
  pageErrors.set(page, errors)
  consoleErrors.set(page, cErrors)
  page.on('pageerror', err => errors.push(err.message))
  page.on('console', msg => {
    if (msg.type() === 'error') {
      const txt = msg.text()
      if (!txt.includes('status of 401') && !txt.includes('status of 409') && !txt.includes('status of 422')) {
        cErrors.push(txt)
      }
    }
  })
  context.on('weberror', event => errors.push(event.error().message))
  await context.route('**/api/v1/**', continueTestRequest)
})

test.afterEach(async ({ page }) => {
  expect(pageErrors.get(page)).toEqual([])
  expect(consoleErrors.get(page)).toEqual([])
})

test('Signed-out users cannot access Module 9 slotting routes', async ({ page }) => {
  for (const path of [
    '/warehouse/slotting',
    '/warehouse/slotting/layout',
    '/warehouse/slotting/recommendations',
    '/warehouse/slotting/optimization',
    '/warehouse/slotting/movement-tasks',
    '/warehouse/slotting/analytics',
    '/warehouse/slotting/history',
  ]) {
    await page.goto(path)
    await expect(page).toHaveURL(/\/login$/)
  }
})

test('Complete Module 9 Review: Floor Plan, Layout/Hierarchy Forms & Validations, Optimization, Recommendations, Movements, Analytics & Responsive', async ({ page }) => {
  const tag = randomBytes(4).toString('hex')
  const email = `slot.${tag}@gmail.com`
  const pwd = 'Password1!'

  await page.goto('/register')
  await page.getByRole('radio', { name: 'warehouse' }).click()
  await page.getByLabel('Warehouse name').fill(`Deccan Slotting ${tag}`)
  await page.getByLabel('Owner/administrator name').fill('Vikram Menon')
  await page.getByLabel('Business email').fill(email)
  await page.getByLabel('Phone number').fill('+919877665544')
  await page.getByLabel('Warehouse address').fill('Patancheru Industrial Estate, Hyderabad')
  await page.getByLabel('Warehouse capacity').fill('4000')
  await page.getByLabel('Password', { exact: true }).fill(pwd)
  await page.getByLabel('Confirm password', { exact: true }).fill(pwd)
  await page.getByRole('checkbox', { name: /Terms of Use/i }).check()
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL('/warehouse/dashboard')
  await expect(page.locator('.notice')).toContainText('Account created successfully')

  // Navigate to Module 9 Product Slotting hub directly (removed from simplified Warehouse Owner sidebar)
  await page.goto('/warehouse/slotting')
  await expect(page).toHaveURL('/warehouse/slotting')
  await expect(page.getByRole('heading', { name: 'Product Slotting & Space Optimization' })).toBeVisible()

  // Seed multi-zone floor layout & scenarios
  await page.getByRole('button', { name: 'Load Slotting Sample' }).click()
  await expect(page.getByText(/Seeded synthetic layout/)).toBeVisible()

  // Floor Plan interactive controls: SVG, Zoom In/Out/Reset, Filters, Search, Rack/Bin click
  const floorSvg = page.getByRole('img', { name: /Warehouse floor plan/ })
  await expect(floorSvg).toBeVisible()
  await expect(floorSvg).toContainText('Zone A')
  await expect(floorSvg).toContainText('Zone B')
  await expect(floorSvg).toContainText('Zone C')
  await page.getByRole('button', { name: 'Zoom in floor plan' }).click()
  await page.getByRole('button', { name: 'Zoom out floor plan' }).click()
  await page.getByRole('button', { name: 'Reset floor plan view' }).click()
  await page.getByLabel('Occupancy filter').selectOption('Full')
  await page.getByLabel('Occupancy filter').selectOption('')
  await page.getByLabel('Floor plan product or bin search').fill('Scanner')
  await page.getByLabel('Floor plan product or bin search').fill('')
  await floorSvg.locator('g', { hasText: 'R01' }).first().click()
  await expect(page.getByText(/Bin Inspection:/)).toBeVisible()

  // Layout & Bins forms + Validations
  const tabs = page.getByRole('navigation', { name: 'Slotting optimization sections' })
  await tabs.getByRole('link', { name: 'Layout & Bins' }).click()

  // 1. Overlapping Zone validation -> 409 error, then valid non-overlapping Zone D
  const zoneSection = page.locator('section', { hasText: 'Add Non-Overlapping Zone' })
  await zoneSection.getByLabel('Code').fill('D')
  await zoneSection.getByLabel('Zone Name').fill('Zone D Overflow')
  await zoneSection.getByLabel('X Start / End (comma)').fill('2,4')
  await zoneSection.getByLabel('Y Start / End (comma)').fill('1,4')
  await zoneSection.getByRole('button', { name: 'Add Zone' }).click()
  await expect(page.getByRole('alert')).toContainText('overlaps existing zone')

  await zoneSection.getByLabel('X Start / End (comma)').fill('15,15')
  await zoneSection.getByLabel('Y Start / End (comma)').fill('1,10')
  await zoneSection.getByRole('button', { name: 'Add Zone' }).click()
  await expect(page.getByText('Created Zone D.')).toBeVisible()

  // 2. Add Aisle -> Rack -> Shelf -> Bin -> Duplicate Bin guard -> Delete occupied bin guard -> Block/Unblock/Delete empty bin
  const aisleSection = page.locator('section', { hasText: 'Add Aisle' })
  await aisleSection.getByRole('combobox', { name: 'Parent Zone' }).selectOption({ label: 'Zone D' })
  await aisleSection.getByRole('button', { name: 'Add Aisle' }).click()
  await expect(page.getByText('Added Aisle A02.')).toBeVisible()

  const rackSection = page.locator('section', { hasText: 'Add Rack & Shelf' })
  await rackSection.getByLabel('Rack X Coord').fill('15')
  await rackSection.getByLabel('Rack Y Coord').fill('2')
  await rackSection.getByRole('button', { name: 'Add Rack' }).click()
  await expect(page.getByText('Added Rack R03.')).toBeVisible()
  await rackSection.getByRole('combobox', { name: 'Rack' }).selectOption({ label: 'Rack R03' })
  await rackSection.getByRole('button', { name: 'Add Shelf' }).click()
  await expect(page.getByText('Added Shelf S03')).toBeVisible()

  const binSection = page.locator('section', { hasText: 'Add Storage Bin' })
  await binSection.getByRole('button', { name: 'Create Bin' }).click()
  await expect(page.getByText(/Added storage bin .*B02/)).toBeVisible()

  // Manual assignment compatibility check: Cold product into Standard bin -> 422
  const assignSection = page.locator('section', { hasText: 'Manual Product Placement' })
  await assignSection.getByLabel('Product').selectOption({ label: 'Chilled Pharma Vial Pack (Cold)' })
  await assignSection.getByLabel('Destination Bin').selectOption({ index: 0 })
  await assignSection.getByRole('button', { name: 'Assign to Bin' }).click()
  await expect(page.getByRole('alert')).toContainText('Cold storage bin')

  // Occupied bin deletion blocked (409); empty bin Block -> Unblock -> Delete succeeds
  const occBinRow = page.locator('tbody tr', { hasText: 'A-A01-R01-S02-B01' })
  await occBinRow.getByRole('button', { name: 'Delete' }).click()
  await expect(page.getByRole('alert')).toContainText('Cannot delete occupied bin')

  const emptyNewRow = page.locator('tbody tr', { hasText: 'B02' }).first()
  await emptyNewRow.getByRole('button', { name: 'Block' }).click()
  await expect(emptyNewRow).toContainText('Blocked')
  await emptyNewRow.getByRole('button', { name: 'Unblock' }).click()
  await emptyNewRow.getByRole('button', { name: 'Delete' }).click()
  await expect(page.getByText(/Deleted bin .*B02/)).toBeVisible()

  // Run configurable Optimization Agent
  await tabs.getByRole('link', { name: 'Run Optimization' }).click()
  await page.getByRole('button', { name: 'Run Slotting Optimization' }).click()
  await expect(page.getByText(/Optimization Run #\d+ completed/)).toBeVisible()
  await expect(page.getByText(/Optimization Summary/)).toBeVisible()

  // Inspect Route on Floor Plan after optimization computes Dijkstra routes
  await tabs.getByRole('link', { name: 'Floor Plan Overview' }).click()
  await page.getByRole('button', { name: /A-A01-R01-S01-B01/ }).first().click()
  await expect(page.getByText(/walkable Dijkstra/)).toBeVisible()

  // Recommendations table: Filters + Reject row + Compare Details + Accept & Create Task
  await tabs.getByRole('link', { name: 'Recommendations' }).click()
  await expect(page.getByRole('cell', { name: /Unmeasured Sample Kit/ })).toBeVisible()
  await expect(page.getByRole('cell', { name: /Oversized Turbine Frame/ })).toBeVisible()

  await page.getByLabel('Filter by ABC class').selectOption('A')
  await page.getByLabel('Filter by ABC class').selectOption('')
  await page.getByLabel('Filter by zone').selectOption('C')
  await page.getByLabel('Filter by zone').selectOption('')

  const scannerRow = page.locator('tbody tr', { hasText: 'Fast-Move Barcode Scanner Kit' }).first()
  await scannerRow.getByRole('button', { name: 'Details' }).click()
  const modal = page.getByRole('dialog', { name: 'Slotting Placement Comparison' })
  await expect(modal).toContainText('PROPOSED PLACEMENT')
  await modal.getByRole('button', { name: 'Accept & Create Task' }).click()
  await expect(page.getByText(/Movement Task #\d+ queued/)).toBeVisible()

  const rejectTarget = page.locator('tbody tr', { hasText: 'Chilled Pharma Vial Pack' }).first()
  await rejectTarget.getByRole('button', { name: 'Reject' }).click()
  await expect(rejectTarget).toContainText('Rejected')

  // Confirm physical movement task
  await tabs.getByRole('link', { name: 'Movement Tasks' }).click()
  await page.getByRole('button', { name: 'Confirm Movement' }).first().click()
  await expect(page.getByText(/Storage bin capacities updated automatically/)).toBeVisible()

  // Analytics & History checks + Inspect Run button
  await tabs.getByRole('link', { name: 'Optimization Analytics' }).click()
  await expect(page.locator('.recharts-surface').first()).toBeVisible()
  await expect(page.getByText('Actual Measured', { exact: true }).first()).toBeVisible()
  await expect(page.getByText('Simulated Estimate', { exact: true }).first()).toBeVisible()

  await tabs.getByRole('link', { name: 'History' }).click()
  await expect(page.getByRole('heading', { name: /Optimization Run History/ })).toBeVisible()
  await page.getByRole('button', { name: 'Inspect' }).first().click()

  // Responsive viewport check across desktop, tablet & narrow mobile
  for (const [width, height] of [[1280, 800], [768, 1024], [375, 812], [320, 640]]) {
    await page.setViewportSize({ width, height })
    await expect(page.locator('h1')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 2)).toBe(true)
  }
})
