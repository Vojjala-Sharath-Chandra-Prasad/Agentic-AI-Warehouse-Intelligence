import { test, expect } from '@playwright/test'

import { injectGoogleMapsStub } from './googleMapsMock'
import { fixture, idle } from './populationFixture'

const overview = '**/warehouse/population-analysis'
const url = '/tests/warehouse.html?population'
const layers = {
  population: [{ id: 3, city: 'Pune', area_name: 'Hinjawadi', latitude: 18.6, longitude: 73.72,
    population: 302000, density_per_km2: 6380, demand_index: 95 }],
  geographic: ['West Park', 'East Park'].map((region_name, id) => ({
    id, region_name, city: 'Pune', latitude: 18.6, longitude: 73.7 + id * 0.05, region_type: 'Candidate location',
  })),
}
const analysis = {
  ...idle, current: true,
  status: 'Ready', processing_status: 'Idle', last_analysis_at: '2026-12-17T09:12:00Z',
  analyzed_regions: 1, errors: ['Previous run interrupted'],
  results: [0, 98.5].map((population_score, candidate_id) => ({
    region_id: 3, candidate_id, population_score, status: 'Completed',
  })),
  history: [{ analyzed_at: '2026-12-17T09:12:00Z', region_count: 1, status: 'Completed' }],
}

const browserErrors = new WeakMap()
test.beforeEach(async ({ page }) => {
  const errors = []
  browserErrors.set(page, errors)
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => {
    if (message.type() !== 'error') return
    const url = message.location().url
    if (url.endsWith('/warehouse/population-analysis') && message.text().includes('503')) return
    errors.push(message.text())
  })
  await injectGoogleMapsStub(page)
  await page.route('**/warehouse/dashboard', route => route.fulfill({ json: {
    centres: {}, facilities: [], plans: [], inventory: [], suppliers: [], orders: [], movement: [], activity: [],
  } }))
})

test.afterEach(async ({ page }) => {
  expect(browserErrors.get(page)).toEqual([])
})

test('Population map, sample score chart, table controls and narrow layouts', async ({ page }) => {
  await page.route(overview, route => route.fulfill({ json: fixture }))
  await page.goto(url)
  await expect(page.locator('.pa-mode')).toContainText('Workspace data')
  await expect(page.locator('.pa-stats strong').first()).toHaveText('18,10,000')
  await expect(page.locator('.pa-map [data-testid="gm-marker"]')).toHaveCount(6)
  await expect(page.locator('.pa-map [data-testid="gm-polygon"]')).toHaveCount(6)
  await expect(page.locator('.pa-map [data-testid="gm-circle-marker"]')).toHaveCount(6)
  await expect(page.getByRole('img', { name: 'Score 92 out of 100' })).toBeVisible()
  await page.screenshot({ path: test.info().outputPath('population.png'), fullPage: true })
  await page.getByTitle('Porur Junction').click()
  await expect(page.locator('.pa-score')).toContainText('Porur')
  await expect(page.locator('.pa-gauge circle').last()).toHaveAttribute('stroke-dasharray', '88 100')
  await page.locator('.gm-mock-close').click()
  await expect(page.locator('.gm-mock-infowindow')).toBeHidden()
  await page.locator('.pa-map [data-testid="gm-circle-marker"]').first().click()
  await expect(page.locator('.pa-score')).toContainText('Ambattur')
  await page.getByRole('button', { name: 'Fit all' }).click()
  await page.getByRole('button', { name: 'Population score', exact: true }).click()
  const rows = page.locator('.pa-comparison tbody tr')
  await expect(rows.first()).toContainText('92/100')
  await page.getByRole('button', { name: 'Population score', exact: true }).click()
  await expect(rows.first()).toContainText('72/100')
  await expect(rows.last()).toContainText('Unavailable')
  await page.getByLabel('Filter by analysis status').selectOption('Processing')
  await expect(rows).toHaveCount(1)
  await rows.getByRole('button').click()
  await expect(page.locator('.gm-mock-infowindow')).toBeHidden()
  await expect(page.getByRole('img', { name: 'Score unavailable' })).toBeVisible()
  const search = page.getByLabel('Search regions or candidates')
  await search.fill('bypass')
  await expect(page.locator('.pa-comparison')).toContainText('No matching regions')
  await page.getByLabel('Filter by analysis status').selectOption('')
  await expect(rows).toHaveCount(1)
  await expect(rows).toContainText('Poonamallee')
  await search.clear()
  await page.evaluate(() => window.scrollTo(0, 0))
  for (const width of [768, 375, 320]) {
    await page.setViewportSize({ width, height: 780 })
    await expect.poll(() => page.evaluate(() => document.body.scrollWidth <= window.innerWidth)).toBe(true)
    await expect(page.locator('.pa-map')).toBeVisible()
    if (width === 375) await page.screenshot({ path: test.info().outputPath('population-mobile.png'), fullPage: true })
  }
  await page.getByLabel('Sort records').selectOption('area_name')
  await expect(rows.first()).toContainText('Ambattur')
  await page.getByRole('button', { name: /Ascending/ }).click()
  await expect(rows.first()).toContainText('Red Hills')
  await page.route(overview, route => route.fulfill({ json: {
    layers: { population: [], geographic: [] }, population_analysis: idle,
  } }))
  await page.getByLabel('Refresh population').click()
  await expect(rows).toHaveCount(0)
  await expect(page.locator('.pa-history')).toContainText('No analysis runs')
  await expect(page.getByRole('button', { name: 'Run analysis' })).toBeDisabled()
  await expect(page.locator('.pa-comparison')).toContainText('No population records.')
})

test('Analysis contract preserves zero, fractional scores and distinct region totals', async ({ page }) => {
  await page.route(overview, route => route.fulfill({ json: { layers, population_analysis: analysis } }))
  await page.goto(url)
  await expect(page.getByRole('img', { name: 'Score 0 out of 100' })).toBeVisible()
  await expect(page.locator('.pa-mode')).toContainText('Workspace data')
  await expect(page.locator('.pa-stats strong')).toHaveText(['3,02,000', '1', 'Hinjawadi', '6,380'])
  await expect(page.locator('.pa-agent')).toContainText('Previous run interrupted')
  await expect(page.locator('.pa-history')).toContainText('17 Dec 2026')
  await page.getByRole('button', { name: /Hinjawadi East Park/ }).click()
  await expect(page.locator('.pa-score')).toContainText('98.5')
  await expect(page.locator('meter').last()).toHaveAttribute('value', '98.5')
})

test('Failed overview and invalid scores stay separate from sample mode, retry restores raw data', async ({ page }) => {
  let attempt = 0
  await page.route(overview, route => {
    attempt++
    if (attempt === 1) return route.fulfill({ status: 503 })
    if (attempt === 2) return route.fulfill({ json: { layers, population_analysis: {
      ...analysis, results: [{ ...analysis.results[0], population_score: 101 }],
    } } })
    return route.fulfill({ json: { layers, population_analysis: idle } })
  })
  await page.goto(url)
  for (let i = 0; i < 2; i++) {
    await expect(page.getByRole('alert')).toContainText('Could not load population')
    await expect(page.locator('.pa-mode')).toHaveCount(0)
    await page.getByRole('button', { name: 'Retry' }).click()
  }
  await expect(page.locator('.pa-comparison tbody')).toContainText('Unscored')
  await expect(page.locator('meter')).toHaveCount(0)
  await page.getByTitle('West Park').click()
  await expect(page.locator('.gm-mock-infowindow')).toContainText('West Park')
})

test('City filtering resets pagination and keeps raw population values separate from scores', async ({ page }) => {
  const population = Array.from({ length: 11 }, (_, id) => ({
    ...layers.population[0], id, city: id === 0 ? 'Mumbai' : 'Pune', area_name: 'Area ' + id, population: id,
  }))
  await page.route(overview, route => route.fulfill({ json: { layers: { population, geographic: [] }, population_analysis: idle } }))
  await page.goto(url)
  const rows = page.locator('.pa-comparison tbody tr')
  await expect(rows).toHaveCount(10)
  await page.getByRole('button', { name: 'Next' }).click()
  await expect(rows).toHaveCount(1)
  await expect(rows).toContainText('Area 0')
  await expect(page.getByRole('button', { name: 'Next' })).toBeDisabled()
  await page.getByRole('button', { name: 'Previous' }).click()
  await expect(page.getByRole('button', { name: 'Previous' })).toBeDisabled()
  await page.getByRole('button', { name: 'Next' }).click()
  await page.getByLabel('Filter by city').selectOption('Pune')
  await expect(rows).toHaveCount(10)
  await expect(rows.first()).toContainText('Area 10')
  await expect(page.locator('.pa-stats strong').first()).toHaveText('55')
  await expect(page.locator('meter')).toHaveCount(0)
})

test('Zoom, fit, each candidate, sorting and keyboard search work with Maps JS API stubbed', async ({ page }) => {
  await page.route(overview, route => route.fulfill({ json: fixture }))
  await page.goto(url)
  await expect(page.locator('.pa-map [data-testid="gm-mock-canvas"]')).toBeVisible()
  const styleGroup = page.getByRole('group', { name: 'Map view style' })
  await styleGroup.getByRole('button', { name: 'Satellite' }).click()
  await expect(page.locator('.pa-map [data-testid="gm-mock-canvas"]')).toHaveAttribute('data-map-type', 'satellite')
  await page.getByRole('button', { name: 'Fit bounds' }).click()
  await page.getByRole('button', { name: 'Fit all' }).click()
  const pins = page.locator('[data-testid="gm-marker"]')
  for (const site of await pins.all()) {
    await site.click()
    const name = await site.getAttribute('title')
    await expect(page.locator('.pa-score')).toContainText(name)
    await expect(page.locator('.pa-active')).toContainText(name)
    await page.locator('.gm-mock-close').click()
    await expect(page.locator('.gm-mock-infowindow')).toBeHidden()
  }
  await expect(page.locator('.pa-map .wm-attribution')).toContainText('Google Maps Platform')
  const rows = page.locator('.pa-comparison tbody tr')
  for (const [label, first, last] of [
    ['Region', 'Ambattur', 'Red Hills'], ['Density / km²', 'Porur', 'Red Hills'],
    ['Population', 'Ambattur', 'Red Hills'], ['Analysis status', 'Completed', 'Processing'],
  ]) {
    const button = page.getByRole('button', { name: label, exact: true })
    await button.click()
    await expect(rows.first()).toContainText(first)
    await button.click()
    await expect(rows.first()).toContainText(last)
  }
  const search = page.getByLabel('Search regions or candidates')
  await search.fill('    ')
  await expect(rows).toHaveCount(6)
  await search.fill('   aVaDI wEsT ')
  await search.press('Enter')
  await expect(rows).toHaveCount(1)
  await rows.getByRole('button').press('Enter')
  await expect(page.locator('.pa-score')).toContainText('Avadi West')
  await search.fill('<script>invalid</script>')
  await expect(rows).toHaveCount(0)
  await search.clear()
  await expect(rows).toHaveCount(6)
})

test('Invalid map and agent data fail closed, then refresh accepts the upper score limit', async ({ page }) => {
  const region = layers.population[0]
  const invalid = [
    { layers: { ...layers, population: [region, region] }, population_analysis: idle },
    { layers: { ...layers, population: [{ ...region, latitude: 91 }] }, population_analysis: idle },
    { population_analysis: idle, layers: { ...layers, geographic: [{ ...layers.geographic[0], geometry: {
      type: 'Polygon', coordinates: [[[72, 19], [73, 19], [73, 18], [72, 18]]],
    } }] } },
    ...[
      { history: [{ ...analysis.history[0], analyzed_at: 'invalid' }] },
      { results: [analysis.results[0], analysis.results[0]] },
      { results: [{ ...analysis.results[0], candidate_id: 999 }] },
      { results: [{ ...analysis.results[0], population_score: -1 }] },
      { results: [{ ...analysis.results[0], population_score: '88' }] },
    ].map(change => ({ layers, population_analysis: { ...analysis, ...change } })),
  ]
  const valid = { layers, population_analysis: {
    ...analysis, errors: [], results: [{ ...analysis.results[0], population_score: 100 }],
  } }
  let attempt = 0
  await page.route(overview, route => route.fulfill({ json: invalid[attempt++] ?? valid }))
  await page.goto(url)
  for (let i = 0; i < invalid.length; i++) {
    await expect(page.getByRole('alert')).toContainText('Could not load population')
    await expect(page.locator('.pa-mode')).toHaveCount(0)
    await page.getByLabel('Refresh population').click()
  }
  await expect(page.getByRole('img', { name: 'Score 100 out of 100' })).toBeVisible()
  await expect(page.locator('meter')).toHaveAttribute('value', '100')
})
