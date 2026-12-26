import { expect, test } from '@playwright/test'

const analysisPath = '/company/location-planning/analysis'
const runEndpoint = '/api/v1/company/coordinator/run'

export async function inspectCoordinator(page, admin) {
  const errors = []
  function track(msg) {
    if (msg.type() === 'error' && !msg.location().url.includes('/geo/tiles/')) {
      errors.push(msg.text())
    }
  }
  page.on('console', track)

  // 1. Company submits a Location Planning Request with budget & transport requirements
  await page.goto('/dashboard/company/new')
  const provider = page.getByLabel('Warehouse provider')
  const providerOption = provider.locator('option').filter({ hasText: 'Avenstra warehouse' })
  await provider.selectOption(await providerOption.last().getAttribute('value'))
  await page.locator('select[name="service"]').selectOption('AI location planning')
  await page.getByLabel('Preferred location or region').fill('Chennai')
  await page.getByLabel('Required storage capacity').fill('500')
  await page.getByLabel('Storage type').selectOption('Ambient')
  await page.getByLabel('Product category').fill('Electronics')
  await page.getByLabel('Expected inventory volume').fill('12000')
  await page.getByLabel('Preferred budget (INR ₹)').fill('150000000')
  await page.getByLabel('Business requirements').fill('24x7 dispatch bay')
  await page.getByLabel('Transportation requirements').fill('NH-48 freight corridor')
  await page.getByRole('button', { name: 'Submit Location Planning Request' }).click()

  await expect(page).toHaveURL(analysisPath)
  await expect(page.getByRole('heading', { level: 1, name: /Agent Execution/ })).toBeVisible()

  // 2. Agent Execution Dashboard: verify all 5 agents start Pending, then run to Completed
  const agentGrid = page.getByRole('region', { name: 'Agent execution dashboard' })
  for (const agentName of [
    'Population Analysis Agent',
    'Demand Forecasting Agent',
    'Accessibility Analysis Agent',
    'Cost and Location Evaluation Agent',
    'Coordinator Agent',
  ]) {
    await expect(agentGrid).toContainText(agentName)
  }

  const runReq = page.waitForResponse(r => r.url().includes(runEndpoint) && r.ok(), { timeout: 25000 })
  await page.getByRole('button', { name: 'Run Multi-Agent Evaluation' }).click()
  const runData = await (await runReq).json()
  expect(runData.status).toBe('Completed')
  expect(runData.agent_statuses.length).toBe(5)
  await expect(agentGrid).toContainText('5 of 5 LangGraph agents completed')

  // 3. Final Recommendation & AI Explanation Panel
  const hero = page.getByRole('region', { name: 'Final AI recommendation' })
  await expect(hero).toContainText('Top Recommended Location')
  const explain = page.getByRole('article', { name: 'AI explanation' })
  await expect(explain).toContainText('Main advantages')
  await expect(explain).toContainText('Cost considerations')
  await expect(explain).toContainText('Accessibility & demand')
  await expect(explain).toContainText('Potential limitations')

  // 4. Google Maps Platform marker interaction
  const map = page.getByRole('region', { name: 'Recommended locations map' })
  await expect(map.locator('[data-testid="gm-marker"]').first()).toBeVisible()
  await map.locator('[data-testid="gm-marker"]').first().click()
  await expect(map.locator('.gm-mock-infowindow')).toContainText('/ 100')
  await page.getByRole('button', { name: 'Fit all' }).click()

  // 5. Comparison Table columns, search, sort
  const table = page.getByRole('region', { name: 'Coordinator location comparison' })
  for (const col of [
    'Rank',
    'Location',
    'Population score',
    'Demand score',
    'Accessibility score',
    'Cost score',
    'Land suitability score',
    'Overall score',
  ]) {
    await expect(table.getByRole('columnheader', { name: col })).toBeVisible()
  }
  await table.getByRole('button', { name: 'Overall score', exact: true }).click()
  await table.getByLabel('Search recommended locations').fill('Chennai')
  await expect(table.locator('tbody tr')).not.toHaveCount(0)
  await table.getByLabel('Search recommended locations').clear()

  // 6. Weight Configuration validation & reweight API call
  const weightsPanel = page.getByRole('region', { name: 'Weight configuration' })
  await expect(weightsPanel).toContainText('Total: 100%')
  await weightsPanel.getByLabel('Population weight percentage').fill('40')
  await expect(weightsPanel).toContainText('Total: 115%')
  await expect(weightsPanel.getByRole('alert')).toContainText('100%')
  await expect(weightsPanel.getByRole('button', { name: 'Apply weights' })).toBeDisabled()
  await weightsPanel.getByRole('button', { name: 'Reset defaults' }).click()
  await expect(weightsPanel).toContainText('Total: 100%')

  await weightsPanel.getByLabel('Population weight percentage').fill('10')
  await weightsPanel.getByLabel('Customer Demand weight percentage').fill('20')
  await weightsPanel.getByLabel('Accessibility weight percentage').fill('10')
  await weightsPanel.getByLabel('Cost weight percentage').fill('40')
  await weightsPanel.getByLabel('Land Suitability weight percentage').fill('20')
  await expect(weightsPanel).toContainText('Total: 100%')
  const rewReq = page.waitForResponse(r => r.url().includes('/reweight') && r.ok())
  await weightsPanel.getByRole('button', { name: 'Apply weights' }).click()
  const reweighted = await (await rewReq).json()
  expect(reweighted.weights.cost).toBe(40)

  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: test.info?.().outputPath?.('coordinator.png') || 'test-results/coordinator.png', fullPage: true })

  // 7. Responsive layout checks
  for (const width of [768, 375, 320]) {
    await page.setViewportSize({ width, height: 820 })
    await expect.poll(() => page.evaluate(() => document.body.scrollWidth <= window.innerWidth)).toBe(true)
  }
  await page.setViewportSize({ width: 1280, height: 820 })

  // 8. Warehouse provider reviews request & runs Coordinator evaluation in admin tab
  await admin.getByRole('link', { name: 'Company Requests', exact: true }).click()
  await admin.reload()
  const chennaiRow = admin.locator('tbody tr').filter({ hasText: 'Chennai' }).filter({ hasText: '500 m²' }).first()
  await chennaiRow.getByText('Details').click()
  const adminDialog = admin.getByRole('dialog')
  await expect(adminDialog).toContainText('Preferred budget')
  const whCoordReq = admin.waitForResponse(r => r.url().includes('/warehouse/coordinator/requests/') && r.url().endsWith('/run') && r.ok(), { timeout: 25000 })
  await adminDialog.getByRole('button', { name: /Coordinator Agent|Re-run AI Agents/ }).click()
  expect((await (await whCoordReq).json()).status).toBe('Completed')
  await expect(adminDialog.getByRole('region', { name: 'Warehouse coordinator review' })).toContainText('Overall')
  await adminDialog.getByRole('button', { name: 'Close' }).click()

  page.off('console', track)
  expect(errors).toEqual([])
}
