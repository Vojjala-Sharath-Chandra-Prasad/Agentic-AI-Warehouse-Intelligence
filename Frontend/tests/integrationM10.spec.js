import { randomBytes } from 'node:crypto'
import { expect, test } from '@playwright/test'
import { injectGoogleMapsStub } from './googleMapsMock'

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
      if (!txt.includes('status of 401')) cErrors.push(txt)
    }
  })
  context.on('weberror', event => errors.push(event.error().message))
  await context.route('**/api/v1/**', continueTestRequest)
  await injectGoogleMapsStub(page)
})

test.afterEach(async ({ page }) => {
  expect(pageErrors.get(page)).toEqual([])
  expect(consoleErrors.get(page)).toEqual([])
})

async function registerAndLogin(page, roleTab, radioRole, fields) {
  await page.goto('/register')
  await page.getByRole('radio', { name: radioRole }).click()
  for (const [label, value] of Object.entries(fields)) {
    const ctrl = (label === 'Password' || label === 'Confirm password')
      ? page.getByLabel(label, { exact: true })
      : page.getByLabel(label)
    await ctrl.fill(value)
  }
  await page.getByRole('checkbox', { name: /Terms of Use/i }).check()
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL(`/${radioRole}/dashboard`)
  await expect(page.locator('.notice')).toContainText('Account created successfully')
}

test('Module 10 Reports Center (9 reports + CSV/PDF), 7-Agent Monitor & Multi-Role Scoping', async ({ page }) => {
  const tag = randomBytes(4).toString('hex')
  const pwd = 'Password1!'
  const whEmail = `wh10.${tag}@gmail.com`
  const coEmail = `co10.${tag}@gmail.com`
  const supEmail = `sup10.${tag}@gmail.com`

  // 1. Warehouse triggers Inventory Agent & Slotting Agent, checks /warehouse/agents and /warehouse/reports
  await registerAndLogin(page, 'Warehouse', 'warehouse', {
    'Warehouse name': `Deccan M10 Hub ${tag}`,
    'Owner/administrator name': 'Arjun Sharma',
    'Business email': whEmail,
    'Phone number': '+919800001122',
    'Warehouse address': 'Shamshabad Logistics Park, Hyderabad',
    'Warehouse capacity': '4500',
    Password: pwd,
    'Confirm password': pwd,
  }, whEmail, pwd)

  await page.goto('/warehouse/inventory')
  await page.getByRole('button', { name: 'Load Sample Data' }).click()
  await expect(page.getByText('Synthetic Development Sample Loaded')).toBeVisible()

  // Verify Light / Dark Theme Switcher persists cleanly in Industrial SaaS header
  const themeBtn = page.getByRole('button', { name: /Switch to dark theme/i })
  await themeBtn.click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByRole('button', { name: /Switch to light theme/i }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')

  await page.goto('/warehouse/inventory/analytics')
  await page.getByRole('button', { name: 'Run Inventory Agent' }).click()
  await expect(page.getByText('Stock Problems Detected')).toBeVisible()

  // Navigate directly to Enterprise Reports Center -> verify 9 reports & exports
  await page.goto('/warehouse/reports')
  await expect(page).toHaveURL('/warehouse/reports')
  await expect(page.getByRole('heading', { name: /Enterprise Reports/ })).toBeVisible()
  const repButtons = page.getByRole('region', { name: 'Available reports' }).locator('button')
  await expect(repButtons).toHaveCount(9)

  // Click every single report tab and ensure clean rendering (no [object Object] or HTTP failures)
  const count = await repButtons.count()
  for (let i = 0; i < count; i++) {
    const btn = repButtons.nth(i)
    const label = (await btn.innerText()).trim()
    await btn.click()
    await expect(page.locator('section.surface h2')).toContainText(label)
    await expect(page.locator('section.surface')).not.toContainText('[object Object]')
  }

  await page.getByRole('button', { name: 'Inventory Status Report' }).click()
  await expect(page.locator('tbody')).toContainText('Corrugated Master Cartons')
  await page.getByRole('button', { name: 'Refresh' }).click()
  await expect(page.locator('tbody')).toContainText('Corrugated Master Cartons')

  // Verify live PDF & CSV export downloads and responses through authenticated session cookies
  const pdfHref = await page.getByRole('link', { name: 'Export PDF' }).getAttribute('href')
  const csvHref = await page.getByRole('link', { name: 'Export CSV' }).getAttribute('href')
  const pdfRes = await page.request.get(pdfHref)
  expect(pdfRes.status()).toBe(200)
  expect((await pdfRes.body()).subarray(0, 8).toString()).toBe('%PDF-1.4')
  const csvRes = await page.request.get(csvHref)
  expect(csvRes.status()).toBe(200)
  expect(await csvRes.text()).toContain('Corrugated Master Cartons')

  // Unified 7-Agent Monitor: filter dropdowns, refresh, and navigation links
  await page.getByRole('link', { name: 'Agent Monitor' }).click()
  await expect(page).toHaveURL('/warehouse/agents')
  await expect(page.getByRole('heading', { name: 'Unified 7-Agent Execution Monitor' })).toBeVisible()
  await expect(page.locator('tbody')).toContainText('Inventory Management Agent')
  await page.getByLabel('Filter agent').selectOption('Inventory Management Agent')
  await expect(page.locator('tbody')).toContainText('Inventory Management Agent')
  await page.getByLabel('Filter status').selectOption('Completed')
  await expect(page.locator('tbody')).toContainText('Completed')
  await page.getByLabel('Filter status').selectOption('Failed')
  await expect(page.locator('tbody')).toContainText('Run Location Planning')
  await page.getByLabel('Filter status').selectOption('')
  await page.getByLabel('Filter agent').selectOption('')
  await page.getByRole('button', { name: 'Refresh' }).click()
  await expect(page.locator('tbody')).toContainText('Inventory Management Agent')
  await page.screenshot({ path: test.info().outputPath('m10-agent-monitor.png'), fullPage: true })

  // Responsive checks across desktop, tablet & mobile on Agent Monitor and Reports Center
  for (const [width, height] of [[1280, 800], [768, 1024], [375, 812]]) {
    await page.setViewportSize({ width, height })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 2)).toBe(true)
  }
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.getByRole('link', { name: 'Open Reports' }).click()
  await expect(page).toHaveURL('/warehouse/reports')

  await page.getByLabel('Account menu').click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL(/\/login$/)

  // 2. Company removed Inventory/Reports routes redirect cleanly and cross-role Warehouse routes stay blocked
  await registerAndLogin(page, 'Company', 'company', {
    'Company name': `Meridian M10 ${tag}`,
    'Contact person': 'Neha Kapoor',
    'Business email': coEmail,
    'Phone number': '+919800002233',
    'Business type': 'FMCG',
    'Company address': 'Madhapur, Hyderabad',
    Password: pwd,
    'Confirm password': pwd,
  }, coEmail, pwd)
  for (const blocked of ['/dashboard/company/reports', '/company/reports-hub']) {
    await page.goto(blocked)
    await expect(page).toHaveURL('/dashboard/company')
  }
  await page.goto('/company/inventory')
  await expect(page).toHaveURL('/dashboard/company/inventory')
  await page.goto('/warehouse/reports')
  await expect(page).toHaveURL('/dashboard/company')
  await page.goto('/warehouse/agents')
  await expect(page).toHaveURL('/dashboard/company')
  await page.getByLabel('Account menu').click()
  await page.getByRole('button', { name: 'Sign out' }).click()

  // 3. Supplier navigates via /dashboard/supplier/transactions CTA & topbar search -> sees only Supplier Requests Report + responsive check
  await registerAndLogin(page, 'Supplier', 'supplier', {
    'Supplier/business name': `Kaveri M10 Supply ${tag}`,
    'Contact person': 'Manoj Patel',
    'Business email': supEmail,
    'Phone number': '+919800003344',
    'Product categories': 'Packaging',
    'Supplier address': 'Uppal IDA, Hyderabad',
    Password: pwd,
    'Confirm password': pwd,
  }, supEmail, pwd)
  await page.goto('/dashboard/supplier/transactions')
  await page.getByRole('link', { name: 'Supplier Reports' }).click()
  await expect(page).toHaveURL('/supplier/reports')
  await expect(page.getByRole('region', { name: 'Available reports' }).locator('button')).toHaveCount(1)
  await page.getByLabel('Search pages').fill('Supplier Request Reports')
  await page.locator('.nav-search a', { hasText: 'Supplier Request Reports' }).click()
  await expect(page).toHaveURL('/supplier/reports')
  await page.setViewportSize({ width: 375, height: 812 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 2)).toBe(true)
})
