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
      // Intentional auth-check / negative validation tests trigger 401/409/422 Chromium network logs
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

test('Signed-out users are redirected from Module 8 routes', async ({ page }) => {
  for (const path of [
    '/warehouse/inventory',
    '/warehouse/inventory/products',
    '/warehouse/suppliers',
    '/warehouse/purchase-requests',
    '/supplier/dashboard',
    '/supplier/incoming-requests',
    '/company/inventory',
    '/company/reports',
  ]) {
    await page.goto(path)
    await expect(page).toHaveURL(/\/login$/)
  }
})

async function registerRole(page, roleTab, fields) {
  await page.goto('/register')
  await page.getByRole('radio', { name: roleTab }).click()
  for (const [label, value] of Object.entries(fields)) {
    const control = (label === 'Password' || label === 'Confirm password')
      ? page.getByLabel(label, { exact: true })
      : page.getByLabel(label)
    await control.fill(value)
  }
  await page.getByRole('checkbox', { name: /Terms of Use/i }).check()
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL(`/${roleTab}/dashboard`)
  await expect(page.locator('.notice')).toContainText('Account created successfully')
  await logout(page)
}

async function loginRole(page, roleTab, email, password) {
  await page.goto('/login')
  await page.getByRole('tab', { name: roleTab }).click()
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/dashboard\//)
}

async function logout(page) {
  await page.getByLabel('Account menu').click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL(/\/login$/)
}

test('End-to-end Module 8 Inventory, Replenishment, Supplier Fulfillment, Receipt & Company Read-Only Flow', async ({ page }) => {
  const tag = randomBytes(4).toString('hex')
  const pwd = 'Password1!'
  const supEmail = `sup.${tag}@gmail.com`
  const supName = `Bharati Supply ${tag}`
  const whEmail = `wh.${tag}@gmail.com`
  const whName = `Deccan Hub ${tag}`
  const coEmail = `co.${tag}@gmail.com`
  const coName = `Vanguard Co ${tag}`

  // 1. Register & populate Supplier catalog + test Catalog Edit / Cancel
  await registerRole(page, 'supplier', {
    'Supplier/business name': supName,
    'Contact person': 'Rohan Kulkarni',
    'Business email': supEmail,
    'Phone number': '+919876543210',
    'Product categories': 'Packaging, Storage',
    'Supplier address': 'Jeedimetla Phase 2, Hyderabad',
    Password: pwd,
    'Confirm password': pwd,
  })
  await loginRole(page, 'Supplier', supEmail, pwd)
  // Verify existing dashboard CTA links cleanly into Live Supplier Portal
  await page.getByRole('link', { name: 'Live Supplier Portal' }).click()
  await expect(page).toHaveURL('/supplier/dashboard')
  const supTabs = page.getByRole('navigation', { name: 'Supplier sections' })
  await supTabs.getByRole('link', { name: 'Product Catalog' }).click()
  await expect(page.getByRole('heading', { name: 'Supplier Operations Portal' })).toBeVisible()
  await page.getByLabel('SKU').fill(`SKU-RACK-${tag}`)
  await page.getByLabel('Product Name').fill('Heavy Pallet Racks')
  await page.getByLabel('Unit Price (INR)').fill('1850')
  await page.getByRole('button', { name: 'Add to Catalog' }).click()
  await expect(page.getByRole('cell', { name: 'Heavy Pallet Racks' })).toBeVisible()
  await page.getByRole('button', { name: 'Edit' }).first().click()
  await expect(page.getByRole('button', { name: 'Update Product' })).toBeVisible()
  await page.getByRole('button', { name: 'Cancel Edit' }).click()
  await expect(page.getByRole('button', { name: 'Add to Catalog' })).toBeVisible()
  await logout(page)

  // 2. Register Warehouse, test portal links, Topbar search, seed sample, CRUD + validations
  await registerRole(page, 'warehouse', {
    'Warehouse name': whName,
    'Owner/administrator name': 'Ananya Verma',
    'Business email': whEmail,
    'Phone number': '+919811112222',
    'Warehouse address': 'Shamshabad Logistics Park, Hyderabad',
    'Warehouse capacity': '3500',
    Password: pwd,
    'Confirm password': pwd,
  })
  await loginRole(page, 'Warehouse', whEmail, pwd)

  // Navigate to Module 8 hub directly (removed from simplified Warehouse Owner sidebar)
  await page.goto('/warehouse/inventory')
  await expect(page).toHaveURL('/warehouse/inventory')
  await expect(page.getByRole('heading', { name: 'Warehouse Inventory Management' })).toBeVisible()

  await page.getByRole('button', { name: 'Load Sample Data' }).click()
  await expect(page.getByText('Synthetic Development Sample Loaded')).toBeVisible()
  await expect(page.getByText('Corrugated Master Cartons')).toBeVisible()

  // Search filter & Sort & Status Filter & Refresh button
  await page.getByLabel('Filter stock status').selectOption('Low stock')
  await expect(page.getByText('Stretch Film Rolls (24 inch)')).toBeVisible()
  await page.getByLabel('Filter stock status').selectOption('')
  await page.getByLabel('Search inventory').fill('Stretch Film')
  await expect(page.getByText('Stretch Film Rolls (24 inch)')).toBeVisible()
  await page.getByLabel('Search inventory').fill('')
  await page.getByRole('button', { name: /Product \/ SKU/ }).click()
  await page.getByRole('button', { name: 'Refresh' }).click()

  // Products CRUD + Duplicate SKU inline modal error + Edit + Soft/Hard Delete
  const invTabs = page.getByRole('navigation', { name: 'Inventory sections' })
  await invTabs.getByRole('link', { name: 'Products' }).click()
  await page.getByRole('button', { name: 'New Product' }).click()
  let dialog = page.getByRole('dialog')
  await dialog.getByLabel('SKU').fill(`SKU-GLV-${tag}`)
  await dialog.getByLabel('Product Name').fill('Safety Gloves Pack')
  await dialog.getByLabel('Unit Price (INR)').fill('220')
  await dialog.getByRole('button', { name: 'Create Product' }).click()
  await expect(page.getByRole('cell', { name: 'Safety Gloves Pack' })).toBeVisible()

  // Duplicate SKU error must surface INSIDE the open dialog
  await page.getByRole('button', { name: 'New Product' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel('SKU').fill(`SKU-GLV-${tag}`)
  await dialog.getByLabel('Product Name').fill('Duplicate Test')
  await dialog.getByRole('button', { name: 'Create Product' }).click()
  await expect(dialog.getByRole('alert')).toContainText('already exists')
  await dialog.getByRole('button', { name: 'Cancel' }).click()

  // Add temporary unused SKU & hard delete it
  await page.getByRole('button', { name: 'New Product' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel('SKU').fill(`SKU-TMP-${tag}`)
  await dialog.getByLabel('Product Name').fill('Temporary Sticker Roll')
  await dialog.getByRole('button', { name: 'Create Product' }).click()
  const tmpRow = page.locator('tbody tr', { hasText: 'Temporary Sticker Roll' })
  await tmpRow.getByRole('button', { name: 'Edit' }).click()
  await page.getByRole('dialog').getByLabel('Product Name').fill('Temporary Sticker Roll v2')
  await page.getByRole('dialog').getByRole('button', { name: 'Save Changes' }).click()
  await expect(page.getByRole('cell', { name: 'Temporary Sticker Roll v2' })).toBeVisible()
  await page.locator('tbody tr', { hasText: 'Temporary Sticker Roll v2' }).getByRole('button', { name: 'Delete' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Confirm Delete' }).click()
  await expect(page.getByRole('cell', { name: 'Temporary Sticker Roll v2' })).toHaveCount(0)

  // Stock-In 100
  await invTabs.getByRole('link', { name: 'Stock In' }).click()
  await page.getByLabel('Catalog Product').selectOption({ label: `Safety Gloves Pack (SKU-GLV-${tag})` })
  await page.getByLabel('Received Quantity').fill('100')
  await page.getByRole('button', { name: 'Confirm Stock-In' }).click()
  await expect(page.getByText('Safety Gloves Pack is now 100 units')).toBeVisible()

  // Stock-Out rejected when > available, accepted when <= available
  await invTabs.getByRole('link', { name: 'Stock Out' }).click()
  const stockOutSelect = page.getByLabel('Inventory Item')
  const gloveOpt = await stockOutSelect.locator('option', { hasText: 'Safety Gloves Pack' }).getAttribute('value')
  await stockOutSelect.selectOption(gloveOpt)
  await page.getByLabel('Outgoing Quantity').fill('150')
  await page.getByRole('button', { name: 'Confirm Stock-Out' }).click()
  await expect(page.getByRole('alert')).toContainText('Insufficient available stock')

  await page.getByLabel('Outgoing Quantity').fill('25')
  await page.getByRole('button', { name: 'Confirm Stock-Out' }).click()
  await expect(page.getByText('updated to 75 on hand')).toBeVisible()

  // Drawer + Stock Adjustment validation (<3 char spaces rejected) + Cycle Count Save
  await invTabs.getByRole('link', { name: 'Inventory Dashboard' }).click()
  await page.getByRole('button', { name: 'Inspect Safety Gloves Pack' }).click()
  const drawer = page.getByRole('complementary', { name: 'Inventory Item Details' })
  await expect(drawer).toBeVisible()
  await drawer.getByRole('button', { name: 'Adjust Stock' }).click()
  const adjDialog = page.getByRole('dialog', { name: 'Adjust Inventory Stock' })
  await adjDialog.getByLabel('New Quantity On Hand').fill('80')
  await adjDialog.getByLabel('Adjustment Reason (Required for Audit Log)').fill('  a  ')
  await adjDialog.getByRole('button', { name: 'Confirm Adjustment' }).click()
  await expect(adjDialog.getByRole('alert')).toContainText('minimum 3 characters')
  await adjDialog.getByLabel('Adjustment Reason (Required for Audit Log)').fill('Physical cycle audit check')
  await adjDialog.getByRole('button', { name: 'Confirm Adjustment' }).click()
  await expect(page.getByText('Stock adjusted: Safety Gloves Pack is now 80 units')).toBeVisible()

  // Transactions filter
  await invTabs.getByRole('link', { name: 'Transactions' }).click()
  await page.getByLabel('Filter transaction type').selectOption('ADJUSTMENT')
  await expect(page.locator('tbody tr').first()).toContainText('ADJUSTMENT')

  // Stock Alerts + Analytics & Agent
  await invTabs.getByRole('link', { name: 'Stock Alerts' }).click()
  await expect(page.getByRole('heading', { name: /Active Stock Alerts/ })).toBeVisible()

  await invTabs.getByRole('link', { name: 'Analytics & AI Agent' }).click()
  await expect(page.locator('.recharts-surface').first()).toBeVisible()
  await page.getByRole('button', { name: 'Run Inventory Agent' }).click()
  await expect(page.getByText('Stock Problems Detected')).toBeVisible()

  await expect(page.getByRole('button', { name: /^Order / })).toHaveCount(0)

  // Suppliers Directory -> View Catalog
  await invTabs.getByRole('link', { name: 'Suppliers' }).click()
  await page.locator('tbody tr', { hasText: supName }).getByRole('button', { name: 'View Catalog' }).click()
  await expect(page.getByRole('cell', { name: 'Heavy Pallet Racks' })).toBeVisible()

  await expect(invTabs.getByRole('link', { name: 'Purchase Requests' })).toHaveCount(0)

  await expect(page.getByRole('button', { name: /New Purchase Request|Request Stock/ })).toHaveCount(0)
  const history = await page.request.post('http://127.0.0.1:8001/api/v1/__test__/supplier-history', {
    params: { supplier_name: supName },
  })
  expect(history.ok()).toBeTruthy()
  await logout(page)

  // 3. Supplier Accepts & Dispatches & Rejects Sample PR -> check Orders & Deliveries tabs
  await loginRole(page, 'Supplier', supEmail, pwd)
  await page.goto('/supplier/incoming-requests')
  const gloveReqRow = page.locator('tbody tr', { hasText: 'Safety Gloves Pack' })
  await gloveReqRow.getByRole('button', { name: 'Accept' }).click()
  await supTabs.getByRole('link', { name: 'Order Processing' }).click()
  await page.locator('tbody tr', { hasText: 'Safety Gloves Pack' }).getByRole('button', { name: 'Dispatch' }).click()
  await page.getByRole('dialog').getByLabel('Transport / LR Reference').fill('LR-E2E-77')
  await page.getByRole('dialog').getByRole('button', { name: 'Confirm Dispatch' }).click()
  await expect(page.getByText('Warehouse confirmation is required')).toBeVisible()

  // Reject validation check on the 25-unit Pending PR assigned to this supplier
  const pendingRow = page.locator('tbody tr', { hasText: 'Euro Wooden Pallets' }).filter({ hasText: '0/25' })
  await pendingRow.getByRole('button', { name: 'Reject' }).click()
  const rejDialog = page.getByRole('dialog')
  await rejDialog.getByLabel(/Reason for Rejection/).fill('   ')
  await rejDialog.getByRole('button', { name: 'Confirm Reject' }).click()
  await expect(rejDialog.getByRole('alert')).toContainText('at least 3 characters')
  await rejDialog.getByLabel(/Reason for Rejection/).fill('Temporarily out of timber pallets')
  await rejDialog.getByRole('button', { name: 'Confirm Reject' }).click()
  await expect(pendingRow).toContainText('Rejected')

  await supTabs.getByRole('link', { name: 'Deliveries & History' }).click()
  await expect(page.locator('tbody')).toContainText('LR-E2E-77')
  await logout(page)

  // 4. Warehouse Confirms Receipt -> Inventory Updated Automatically (80 + 40 = 120)
  await loginRole(page, 'Warehouse', whEmail, pwd)
  await page.goto('/warehouse/inventory/stock-in')
  await expect(page.locator('.m8-toolbar').filter({ hasText: 'LR-E2E-77' })).toContainText('Safety Gloves Pack')
  await page.getByRole('button', { name: 'Confirm Receipt' }).first().click()
  await expect(page.getByText('Inventory updated automatically')).toBeVisible()
  await invTabs.getByRole('link', { name: 'Inventory Dashboard' }).click()
  await expect(page.locator('tbody tr').filter({ hasText: 'Safety Gloves Pack' })).toContainText('120')

  // Responsive check across desktop, tablet & narrow mobile viewports
  for (const [width, height] of [[1280, 800], [768, 1024], [375, 812], [320, 640]]) {
    await page.setViewportSize({ width, height })
    await expect(page.locator('h1')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 2)).toBe(true)
  }
  await page.setViewportSize({ width: 1280, height: 800 })
  await logout(page)

  // 5. Company User Read-Only Authorized View across all 3 Company routes
  await registerRole(page, 'company', {
    'Company name': coName,
    'Contact person': 'Siddharth Nair',
    'Business email': coEmail,
    'Phone number': '+919822223333',
    'Business type': 'FMCG Distribution',
    'Company address': 'Banjara Hills, Hyderabad',
    Password: pwd,
    'Confirm password': pwd,
  })
  await loginRole(page, 'Company', coEmail, pwd)
  await page.goto('/company/inventory')
  await expect(page).toHaveURL('/dashboard/company/inventory')
  await page.goto('/company/reports')
  await expect(page).toHaveURL('/dashboard/company')
  await page.goto('/company/assigned-warehouses')
  await expect(page).toHaveURL('/dashboard/company/my-warehouses?tab=assigned')
  await expect(page.getByRole('heading', { name: /Assigned Warehouses/ })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Add Product' })).toHaveCount(0)
})
