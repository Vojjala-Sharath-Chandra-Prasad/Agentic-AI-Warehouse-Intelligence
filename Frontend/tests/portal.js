import { Buffer } from 'node:buffer'
import { expect, test } from '@playwright/test'
import { inspectCoordinator } from './coordinator'
import { inspectDemand } from './demand'

export async function inspectPortal(page, role, registeredProvider) {
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  const mobile = page.viewportSize().width <= 960
  const heading = page.getByRole('heading', { level: 1 })
  await expect(heading).toContainText(
    new RegExp(role === 'warehouse' ? 'warehouse owner dashboard' : role + ' dashboard', 'i'),
  )
  const breadcrumb = page.getByRole('navigation', { name: 'Breadcrumb' })
  await expect(breadcrumb).toContainText('Overview')
  if (role === 'warehouse') {
    await page.getByLabel('Land metric').selectOption('land')
    await page.getByLabel('Land metric').selectOption('rental')
  } else if (role === 'supplier') {
    await expect(page.getByRole('heading', { name: 'Order Volume Trend' })).toBeVisible()
    await expect(page.getByText('No purchase orders recorded yet.')).toBeVisible()
    await expect(page.getByText('No incoming requests yet.')).toBeVisible()
  } else {
    await page.getByLabel('Chart period').selectOption('14')
    await expect(page.locator('.recharts-surface').first()).toBeVisible()
  }
  await page.screenshot({ path: test.info().outputPath('dashboard.png'), fullPage: true })
  await page.getByLabel('Notifications').click()
  if (role === 'warehouse') {
    await page.getByRole('button', { name: 'Mark all as read' }).click()
    await expect(page.locator('.bell i')).toHaveCount(0)
  } else {
    await expect(page.getByText(role === 'supplier' ? 'Recent preview activity' : 'Request activity')).toBeVisible()
  }
  await page.keyboard.press('Escape')
  await page.getByLabel('Search pages').fill('profile')
  await expect(page.locator('.nav-search a')).toHaveCount(1)
  await page.keyboard.press('Escape')
  if (mobile) await page.getByLabel('Open navigation').click()
  else {
    await page.getByLabel('Collapse sidebar').click()
    await page.getByLabel('Expand sidebar').click()
  }

  const sidebarHeading = {
    warehouse: 'Warehouse Owner',
    company: 'Company',
    supplier: 'Supplier portal',
  }[role]
  await expect(page.locator('.sidebar > p').first()).toContainText(sidebarHeading)

  const links = page.locator('.sidebar nav a')
  const entries = await links.evaluateAll(list => list.map(link => link.getAttribute('aria-label')))
  expect(entries.length).toEqual({ warehouse: 5, company: 11, supplier: 9 }[role])
  if (role === 'warehouse') {
    expect(entries).toEqual([
      'Dashboard',
      'Land and Rental Cost',
      'Company Requests',
      'Nearby Warehouse Services',
      'Profile and Settings',
    ])
  } else if (role === 'company') {
    expect(entries).toEqual([
      'Dashboard',
      'Request New Warehouse',
      'AI Location Planning',
      'My Warehouses',
      'Nearby Warehouse Services',
      'Inventory',
      'Order History',
      'Analytics',
      'Supplier Management',
      'Warehouse Management',
      'Profile and Settings',
    ])
  }

  for (const [index, label] of entries.entries()) {
    if (mobile && index > 0) await page.getByLabel('Open navigation').click()
    await links.nth(index).click()
    await expect(heading).toContainText(label)
    await expect(breadcrumb.locator('[aria-current=page]')).toHaveText(index ? label : 'Overview')

    if (label === 'Land and Rental Cost') {
      await expect(page.getByRole('heading', { level: 2, name: 'Import Land and Rental Cost Data' })).toBeVisible()
      const csv = [
        'site_code,land_location,city,available_area_m2,land_cost_inr_sqm,rental_cost_inr_sqm_month,zoning',
        'LND-WH-1,Shamshabad Park,Hyderabad,6500,14500,260,Logistics Park',
        'LND-WH-2,Oragadam Park,Chennai,8500,15200,275,Logistics Park',
      ].join('\n') + '\n'
      await page.getByLabel('Browse file for Land and Rental Cost Data').setInputFiles({
        name: 'land-wh.csv',
        mimeType: 'text/csv',
        buffer: Buffer.from(csv),
      })
      await expect(page.getByText('Validated · Ready')).toBeVisible()
      await page.getByRole('button', { name: /Submit 2 valid records/ }).click()
      await expect(page.locator('tbody')).toContainText('LND-WH-1')
      await expect(page.locator('tbody')).toContainText('LND-WH-2')
    }

    if (label === 'Company Requests') {
      await page.getByRole('button', { name: 'Record request' }).click()
      const dialog = page.getByRole('dialog')
      await dialog.getByLabel('Company name').fill('Avenstra Retail')
      await dialog.getByLabel('Service').selectOption('Warehouse establishment')
      await dialog.getByLabel('City').fill('Chennai')
      await dialog.getByLabel('Space (m²)').fill('340')
      await dialog.getByLabel('Storage type').selectOption('Ambient')
      await dialog.getByLabel('Requirements').fill('Packaging and labelling')
      await dialog.getByRole('button', { name: 'Save' }).click()
      await page.getByRole('button', { name: 'Details' }).first().click()
      await page.getByRole('button', { name: 'Start review' }).click()
      await expect(page.locator('tbody tr').first()).toContainText('Under review')
    }

    if (label === 'Nearby Warehouse Services' && role === 'warehouse') {
      await expect(page.getByLabel('Nearby warehouse services Google Map')).toBeVisible()
      const location = page.getByRole('combobox', { name: 'Center location search' })
      const viewport = page.viewportSize()
      await location.clear()
      await expect(location).toHaveAttribute('placeholder', 'Search city or address')
      for (const width of [viewport.width, 320]) {
        await page.setViewportSize({ width, height: viewport.height })
        expect(await location.evaluate(input => {
          const style = getComputedStyle(input)
          const context = document.createElement('canvas').getContext('2d')
          context.font = style.font
          const needed = context.measureText(input.placeholder).width + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight)
          return input.clientWidth >= needed && input.getBoundingClientRect().right <= innerWidth
        })).toBe(true)
      }
      await page.setViewportSize(viewport)
      const searchRoute = '**/api/v1/maps/places/search'
      await page.route(searchRoute, route => route.fulfill({ json: {
        places: route.request().postDataJSON().query === 'Pune'
          ? [{ address: 'Pune, Maharashtra', latitude: 18.52, longitude: 73.85 }] : [],
      } }))
      await location.fill('Unknown location')
      await page.getByRole('button', { name: 'Search Nearby' }).click()
      await expect(page.getByText(/Location not found/)).toBeVisible()
      await location.fill('Pune')
      const nearby = page.waitForRequest('**/api/v1/maps/nearby')
      await location.press('Enter')
      expect((await nearby).postDataJSON()).toMatchObject({ latitude: 18.52, longitude: 73.85 })
      await expect(location).toHaveValue('Pune, Maharashtra')
      await page.unroute(searchRoute)
      await page.getByRole('button', { name: 'Add warehouse' }).click()
      await page.getByRole('dialog').getByLabel('Name').fill('Transviora Chennai Centre')
      await page.getByRole('dialog').getByLabel('Location', { exact: true }).fill('Chennai')
      await page.getByLabel('Space (m²)').fill('1400')
      await page.getByLabel('Occupied area (m²)').fill('1200')
      await page.getByRole('button', { name: 'Save' }).click()
      await expect(page.getByText('Transviora Chennai Centre').first()).toBeVisible()
    }

    if (label === 'Nearby Warehouse Services' && role === 'company') {
      await expect(page.getByLabel('Nearby warehouse services Google Map')).toBeVisible()
      await expect(page.getByRole('region', { name: 'Nearby warehouse service directory' })).toBeVisible()
    }

    if (label === 'My Warehouses') {
      const tabs = page.getByRole('navigation', { name: 'My Warehouses sections' })
      await expect(tabs.getByRole('button', { name: /Requests/ })).toBeVisible()
      await expect(tabs.getByRole('button', { name: /Proposals/ })).toBeVisible()
      await expect(tabs.getByRole('button', { name: /Assigned Warehouses/ })).toBeVisible()
    }

    if (label === 'Request New Warehouse') {
      await expect(page.getByLabel('Warehouse provider').or(page.getByText('No warehouse providers are available yet.'))).toBeVisible()
      if (await page.getByText('No warehouse providers are available yet.').isVisible()) continue
      const provider = page.getByLabel('Warehouse provider')
      const testProvider = provider.locator('option').filter({ hasText: 'Avenstra warehouse · #' })
      if (!registeredProvider) continue
      await expect(testProvider).toHaveCount(1)
      await provider.selectOption(await testProvider.last().getAttribute('value'))
      await page.getByLabel('Preferred location or region').fill('Kochi')
      await page.getByLabel('Required storage capacity').fill('180')
      await page.getByLabel('Storage type').selectOption('Ambient')
      await page.getByLabel('Product category').fill('Packaging')
      await page.getByLabel('Expected inventory volume').fill('8500')
      await page.getByLabel('Business requirements').fill('Distribution facility')
      await page.getByLabel('Transportation requirements').fill('Truck access')
      await page.getByLabel('Additional instructions').fill('Weekday receiving')
      await page.getByRole('button', { name: 'Submit request' }).click()
      await expect(page).toHaveURL(/\/dashboard\/company\/my-warehouses\?tab=requests/)
      await expect(page.locator('tbody')).toContainText('Kochi')
    }

    if (label.includes('Location Planning')) {
      await expect(page.getByLabel('AI Location Planning Google Map')).toBeVisible()
      await expect(page.getByRole('button', { name: 'Find Nearby Hubs' })).toBeVisible()
    }

    if (label === 'Product Management') {
      await page.getByRole('button', { name: 'Add Product' }).click()
      const form = page.locator('main form')
      await form.getByPlaceholder('SKU', { exact: true }).fill('SKU-PKG-003')
      await form.getByPlaceholder('Product name').fill('Carton labels')
      await form.getByPlaceholder('Category').fill('Packaging')
      await form.getByPlaceholder('Unit Price (INR)').fill('49')
      await form.getByPlaceholder('Available Qty').fill('120')
      await form.getByPlaceholder('Lead time (days)').fill('2')
      await form.getByRole('button', { name: 'Save Product' }).click()
      await expect(page.locator('tbody')).toContainText('Carton labels')
    }
    if (['Incoming Requests', 'Order Management', 'Delivery Tracking'].includes(label)) {
      // A newly registered supplier has no assigned orders in the live workspace.
      await expect(page.getByText('No matching purchase requests.')).toBeVisible()
    }
    if (label === 'System Overview') await expect(page.getByText('SYSTEM OPERATIONAL')).toBeVisible()
    expect(await page.evaluate(() => document.body.scrollWidth <= window.innerWidth), label).toBe(true)
  }

  await breadcrumb.getByRole('link').click()
  await expect(page).toHaveURL('/dashboard/' + role)
  if (role === 'supplier') await page.goto('/dashboard/' + role + '/system')

  if (role === 'company') {
    const removedCompany = ['System Overview', 'Inventory Overview', 'Reports', 'My Requests', 'Warehouse Proposals']
    for (const text of removedCompany) {
      expect(entries.includes(text)).toBe(false)
      await page.getByLabel('Search pages').fill(text)
      await expect(page.locator('.nav-search a')).toHaveCount(0)
    }
    expect(entries.includes('Assigned Warehouses')).toBe(false)
    await page.keyboard.press('Escape')
    await page.getByLabel('Account menu').click()
    await expect(page.getByRole('link', { name: 'System Overview' })).toHaveCount(0)
    await page.keyboard.press('Escape')
    for (const gone of ['system', 'reports']) {
      await page.goto('/dashboard/company/' + gone)
      await expect(page).toHaveURL('/dashboard/company')
    }
  }

  if (role === 'warehouse') {
    const retired = ['purchases', 'data-customers', 'data-population', 'data-roads', 'system', 'data-products']
    for (const url of [...retired.map(p => '/dashboard/warehouse/' + p), '/warehouse/purchase-requests']) {
      await page.goto(url)
      await expect(page).toHaveURL('/dashboard/warehouse')
    }
    await page.goto('/dashboard/warehouse/data-land')
    await expect(page).toHaveURL('/dashboard/warehouse/land')
    await page.goto('/dashboard/warehouse/facilities')
    await expect(page).toHaveURL('/dashboard/warehouse/nearby')
    await page.goto('/dashboard/warehouse')

    const removedLabels = ['Purchase Request', 'Customer Data', 'Population Data', 'Road and Highway Data', 'System Overview', 'Product Data', 'Location Planning', 'Inventory', 'Supplier Management', 'Geographic Data', 'Order History']
    for (const text of removedLabels) {
      expect(entries.some(label => label.includes(text))).toBe(false)
      await page.getByLabel('Search pages').fill(text)
      await expect(page.locator('.nav-search a')).toHaveCount(0)
    }
    await page.keyboard.press('Escape')
    await page.getByLabel('Account menu').click()
    await expect(page.getByRole('link', { name: 'System Overview' })).toHaveCount(0)
    await page.keyboard.press('Escape')

    await expect(page.locator('.wh-stat')).toHaveCount(4)
    for (const [index, slug] of ['land', 'requests', 'nearby', 'nearby'].entries()) {
      await expect(page.locator('.wh-stat').nth(index)).toHaveAttribute('href', '/dashboard/warehouse/' + slug)
    }
    await expect(page.locator('.wh-ring')).toContainText('45%')
    await expect(page.locator('.recharts-bar-rectangle').first()).toBeVisible()
    await page.getByLabel('Land metric').selectOption('land')
    await expect(page.locator('.recharts-bar-rectangle').first()).toBeVisible()
    await expect(page.locator('.portal-content')).not.toContainText(/Supplier Order Status|Pending Supplier Orders|Purchase Requests/)
    await expect(page.getByRole('button', { name: /Review request/ })).toBeVisible()

    for (const width of [1920, 1440, 1366, 1024, 768, 375, 320]) {
      await page.setViewportSize({ width, height: 900 })
      await expect.poll(() => page.evaluate(() => document.body.scrollWidth <= innerWidth)).toBe(true)
      await expect.poll(() => page.evaluate(() => {
        const sidebar = document.querySelector('.sidebar').getBoundingClientRect()
        const left = document.querySelector('.wh-stats').getBoundingClientRect().left
        return innerWidth > 960 ? sidebar.width > 0 && left >= sidebar.right : sidebar.width === 0
      }), { message: 'Dashboard metrics clear the sidebar at ' + width + 'px' }).toBe(true)
      await page.screenshot({ path: test.info().outputPath('operations-' + width + '.png'), fullPage: true, animations: 'disabled' })
    }
    await page.setViewportSize({ width: 1280, height: 820 })
    await page.getByRole('button', { name: /Review request/ }).click()
    await page.getByRole('button', { name: 'Approve' }).click()
    await expect(page.locator('.wh-queue').first()).toContainText('Approved')
    await page.reload()
    await expect(page.locator('.wh-queue').first()).toContainText('Approved')
    await inspectDemand(page)
  }
  expect(errors).toEqual([])
}

export async function inspectHandoff(page, admin) {
  await admin.getByRole('link', { name: 'Company Requests', exact: true }).click()
  const request = admin.locator('tbody tr').filter({ hasText: 'Kochi' })
  const dialog = admin.getByRole('dialog')
  for (const [action, expected] of [['Start review', 'Under review'], ['Approve', 'Approved']]) {
    await request.getByText('Details').click()
    await expect(dialog).toContainText('Weekday receiving')
    await dialog.getByRole('button', { name: action }).click()
    await expect(request).toContainText(expected)
  }
  await request.getByText('Details').click()
  await dialog.getByRole('checkbox').first().check()
  await dialog.getByRole('checkbox').last().check()
  await dialog.getByLabel('Reference city').last().selectOption('Chennai')
  await dialog.getByLabel('Freight road distance').first().fill('1')
  await dialog.getByLabel('Freight road distance').last().fill('3')
  await dialog.getByLabel('Proposal terms').fill('Weekday dispatch available')
  await dialog.getByRole('button', { name: 'Analyze sites' }).click()
  await expect(dialog).toContainText('Private draft', { timeout: 20000 })
  await page.goto('/dashboard/company/proposals')
  await expect(page).toHaveURL('/dashboard/company/my-warehouses?tab=proposals')
  await expect(page.getByText('No published proposals yet')).toBeVisible()
  await dialog.getByRole('button', { name: 'Publish proposal' }).click()
  await expect(dialog).toContainText('Published')
  await dialog.getByRole('button', { name: 'Close' }).click()
  await page.reload()
  await page.getByText('Compare locations').click()
  await expect(page.locator('tbody tr')).toHaveCount(2)
  await expect(page.locator('[data-testid="gm-marker"]').filter({ hasText: 'Transviora Chennai Centre' })).toBeVisible()
  await page.locator('tbody button').last().click()
  await expect(page.locator('tbody button').last()).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('[data-testid="gm-marker"]').filter({ hasText: 'Avenstra warehouse' })).toBeVisible()
  for (const width of [1280, 375, 320]) {
    await page.setViewportSize({ width, height: 850 })
    await expect.poll(() => page.evaluate(() => document.body.scrollWidth <= innerWidth)).toBe(true)
    await page.evaluate(() => window.scrollTo(0, 0))
    await page.screenshot({ path: test.info().outputPath('planning-' + width + '.png'), fullPage: true })
  }
  await page.getByText('Review proposal').click()
  await expect(page).toHaveURL(/\/dashboard\/company\/my-warehouses\?tab=proposals#offer-/)
  await page.getByText('Accept proposal').click()
  await page.getByText('Confirm decision').click()
  await page.getByText('View assignment').click()
  await expect(page).toHaveURL('/dashboard/company/my-warehouses?tab=assigned')
  await expect(page.locator('tbody')).toContainText('180 m²')

  await page.goto('/dashboard/company/nearby')
  await expect(page.getByLabel('Nearby warehouse services Google Map')).toBeVisible()
  await page.getByLabel('Filter nearby warehouses').fill('Transviora Chennai Centre')
  await expect(page.getByRole('region', { name: 'Nearby warehouse service directory' }).locator('tbody')).toContainText('Transviora Chennai Centre')
  await expect(page.getByRole('region', { name: 'Regional land and rental cost benchmarks' }).locator('tbody')).toContainText('Hyderabad')

  for (const route of ['', '/new', '/my-warehouses', '/nearby']) {
    await page.goto('/dashboard/company' + route)
    await expect(page.locator('.wh-stats, .co-form, .records, .dm-shell').first()).toBeVisible()
    expect(await page.evaluate(() => document.body.scrollWidth <= innerWidth)).toBe(true)
  }
  await page.setViewportSize({ width: 1280, height: 820 })
  await page.goto('/dashboard/company')
  await expect(page.locator('.wh-stats')).toContainText('Assigned Warehouses')
  await expect(page.locator('.recharts-surface').first()).toBeVisible()
  await page.screenshot({ path: test.info().outputPath('customer.png'), fullPage: true })
  await inspectCoordinator(page, admin)
}
