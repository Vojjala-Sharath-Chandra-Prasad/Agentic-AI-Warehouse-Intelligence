import { randomBytes } from 'node:crypto'
import { expect, test } from '@playwright/test'
import { injectGoogleMapsStub } from './googleMapsMock'

test('Google Maps Platform JS API, Places Autocomplete, Nearby Services, Routes API, and unconfigured key state work cleanly', async ({ page }) => {
  await page.route('**/api/v1/maps/nearby', route => route.fulfill({
    status: 200,
    json: {
      center: { latitude: 17.385, longitude: 78.4867 },
      radius_km: 25,
      internal_services: [
        {
          id: 'wh-1',
          warehouse_id: 1,
          name: 'Deccan Cold Vault (Internal)',
          category: 'Warehouse',
          address: 'Shamshabad, Hyderabad',
          city: 'Hyderabad',
          state: 'Telangana',
          latitude: 17.2403,
          longitude: 78.4294,
          capacity: 12000,
          available_area: 7000,
          straight_line_km: 16.5,
          is_demo: true,
          data_source: 'DEMO DATA',
          source: 'internal_warehouse',
        },
      ],
      google_places: [
        {
          place_id: 'park-1',
          name: 'Deccan Logistics Park (Google Place)',
          address: 'NH-44, Shamshabad, Hyderabad',
          city: 'Hyderabad',
          state: 'Telangana',
          latitude: 17.245,
          longitude: 78.435,
          rating: 4.6,
          straight_line_km: 15.8,
          source: 'google_places',
        },
      ],
      google_notice: null,
    },
  }))

  await page.route('**/api/v1/maps/routes', route => route.fulfill({
    status: 200,
    json: {
      distance_km: 22.4,
      travel_time_min: 31.0,
      path: [[17.385, 78.4867], [17.245, 78.435]],
      alternatives: [{ index: 1, distance_km: 25.1, travel_time_min: 36.0, path: [[17.385, 78.4867], [17.25, 78.44]], summary: 'Outer Ring Rd' }],
      source: 'google_routes',
      disclaimer: 'Driving distances and travel times reflect standard passenger routes from Google Routes API and do not include commercial truck weight or height restrictions.',
    },
  }))

  // Inject deterministic Google Maps JS API & Places API (New) stub
  await injectGoogleMapsStub(page, {
    places: [
      {
        place_id: 'ChIJ_shamshabad_1',
        name: 'Shamshabad Logistics Zone',
        address: 'Shamshabad, Hyderabad, Telangana 501218, India',
        city: 'Hyderabad',
        state: 'Telangana',
        postal_code: '501218',
        latitude: 17.2403,
        longitude: 78.4294,
      },
    ],
  })

  const tag = randomBytes(4).toString('hex')
  await page.goto('/register')
  await page.getByRole('radio', { name: 'Company' }).click()
  await page.getByLabel('Company name').fill(`GMap Co ${tag}`)
  await page.getByLabel('Contact person').fill('Anil Kumar')
  await page.getByLabel('Business email').fill(`gmap.${tag}@gmail.com`)
  await page.getByLabel('Phone number').fill('+919876543210')
  await page.getByLabel('Business type').fill('Retail')

  // Verify Google Places Autocomplete populates verified coordinates cleanly on Registration
  await page.getByLabel('Company address').fill('Shamshabad')
  await page.getByRole('option', { name: /Shamshabad Logistics Zone/i }).click()
  await expect(page.getByText(/Coordinates verified \(17\.2403, 78\.4294\)/)).toBeVisible()

  await page.getByLabel('Password', { exact: true }).fill('Password1!')
  await page.getByLabel('Confirm password', { exact: true }).fill('Password1!')
  await page.getByRole('checkbox', { name: /Terms of Use/i }).check()
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL('/company/dashboard')

  // Navigate to AI Location Planning
  await page.getByRole('link', { name: 'AI Location Planning' }).click()
  await expect(page).toHaveURL('/dashboard/company/planning')
  await expect(page.getByText('Google Maps Platform').first()).toBeVisible()

  // Switch Roadmap <-> Satellite map types
  const styleGroup = page.getByRole('group', { name: 'Map view style' })
  await styleGroup.getByRole('button', { name: 'Satellite' }).click()
  await expect(styleGroup.getByRole('button', { name: 'Satellite' })).toHaveAttribute('aria-pressed', 'true')
  await styleGroup.getByRole('button', { name: 'Roadmap' }).click()
  await expect(styleGroup.getByRole('button', { name: 'Roadmap' })).toHaveAttribute('aria-pressed', 'true')

  // Discover Nearby Hubs and calculate Routes API distance
  await page.getByRole('button', { name: 'Find Nearby Hubs' }).click()
  await expect(page.getByText('Deccan Logistics Park (Google Place)').first()).toBeVisible()
  await page.getByRole('button', { name: 'Route' }).first().click()
  await expect(page.getByText(/22\.4 km · 31 min drive/)).toBeVisible()
  await expect(page.locator('[data-testid="gm-polyline"]').first()).toBeVisible()

  // Navigate to Nearby Warehouse Services & verify category, radius, rating filters
  await page.getByRole('link', { name: 'Nearby Warehouse Services' }).first().click()
  await expect(page).toHaveURL('/dashboard/company/nearby')
  await page.getByLabel('Service category').selectOption('Cold storage facilities')
  await page.getByLabel('Search radius').selectOption('50')
  await page.getByLabel('Minimum rating').selectOption('4')
  await page.getByRole('button', { name: 'Search Nearby' }).click()
  await expect(page.getByText('Deccan Cold Vault (Internal)').first()).toBeVisible()
  await expect(page.getByText('DEMO DATA').first()).toBeVisible()
  await expect(page.getByLabel('Map marker legend')).toBeVisible()
})

test('Missing frontend Maps API key shows clean error notice without fallback map provider', async ({ page }) => {
  await page.route('**/api/v1/auth/me', route => route.fulfill({
    status: 200,
    json: {
      user: {
        id: 77,
        full_name: 'Owner Demo',
        email: 'owner.nomap@gmail.com',
        role: 'warehouse',
        organization_name: 'NoMap Hub',
        is_active: true,
      },
      expires_at: null,
    },
  }))
  await page.route('**/api/v1/warehouse/dashboard', route => route.fulfill({
    status: 200,
    json: {
      facilities: [{ id: 1, name: 'Test Hub', city: 'Hyderabad', capacity: 1000, used: 200, status: 'Available' }],
      plans: [],
      inventory: [],
      suppliers: [],
      orders: [],
      movement: [],
      activity: [],
      centres: {},
      land_parcels: [],
    },
  }))

  await page.goto('/warehouse/dashboard')
  await expect(page.getByText('Google Maps Unavailable')).toBeVisible()
  await expect(page.getByText(/VITE_GOOGLE_MAPS_API_KEY/)).toBeVisible()
})
