import { randomBytes } from 'node:crypto'
import { expect, test } from '@playwright/test'
import { inspectHandoff, inspectPortal } from './portal'
import { injectGoogleMapsStub } from './googleMapsMock'

// Fail closed if a local environment override points at the regular API.
function continueTestRequest(route) {
  const origin = new URL(route.request().url()).origin
  return origin === 'http://127.0.0.1:8001' ? route.continue() : route.abort()
}

const pageErrors = new WeakMap()

test.beforeEach(async ({ context, page }) => {
  const errors = []
  pageErrors.set(page, errors)
  context.on('weberror', event => errors.push(event.error().name))
  await context.route('**/api/v1/**', continueTestRequest)
  await injectGoogleMapsStub(page)
})

test.afterEach(async ({ page }) => {
  expect(pageErrors.get(page)).toEqual([])
})

test('reset verification stays out of browser history and storage and ends on exit or reload', async ({ page }) => {
  const token = randomBytes(32).toString('hex')
  await page.route('**/auth/forgot-password', route => route.fulfill({ json: {} }))
  await page.route('**/auth/verify-otp', route => route.fulfill({ json: { reset_token: token } }))

  for (const action of ['reload', 'leave']) {
    await page.goto('/forgot-password')
    await page.getByLabel('Registered Gmail address').fill(`reset${randomBytes(6).toString('hex')}@gmail.com`)
    await page.getByRole('button', { name: 'Send OTP' }).click()
    for (let i = 1; i <= 6; i++) {
      await page.getByLabel(`OTP digit ${i}`).fill(String(i))
    }
    await page.getByRole('button', { name: 'Verify OTP' }).click()
    await expect(page.getByRole('button', { name: 'Reset Password' })).toBeVisible()

    // Return only booleans so a regression cannot print the token or browser data.
    const exposed = await page.evaluate(value => ({
      url: window.location.href.includes(value),
      history: JSON.stringify(window.history.state).includes(value),
      local: JSON.stringify(window.localStorage).includes(value),
      session: JSON.stringify(window.sessionStorage).includes(value),
    }), token)
    expect(exposed).toEqual({ url: false, history: false, local: false, session: false })

    if (action === 'reload') {
      await page.reload()
    } else {
      await page.goBack()
      await expect(page.getByRole('heading', { name: 'Forgot Password' })).toBeVisible()
      await page.goForward()
    }
    await expect(page.getByRole('alert')).toContainText('OTP verification is required')
  }
})

test('Gmail validation, direct reset guard, and full OTP forgot-verify-reset E2E flow', async ({ page }) => {
  const tag = randomBytes(4).toString('hex')
  const email = `otp.flow.${tag}@gmail.com`
  const oldPw = 'OldPass123!'
  const newPw = 'NewPass456@'

  await page.setViewportSize({ width: 320, height: 640 })
  await page.goto('/forgot-password')
  await expect(page.getByRole('heading', { name: 'Forgot Password' })).toBeVisible()
  expect(await page.evaluate(() => document.body.scrollWidth <= window.innerWidth)).toBe(true)

  // Invalid Gmail formats blocked without calling backend
  for (const bad of ['warehouse@yahoo.com', 'user@gmail.co', 'usergmail.com']) {
    await page.getByLabel('Registered Gmail address').fill(bad)
    await page.getByRole('button', { name: 'Send OTP' }).click()
    await expect(page.getByRole('alert')).toContainText('Please enter a valid Gmail address ending with @gmail.com.')
  }

  await page.getByRole('link', { name: 'Back to Login' }).click()
  await expect(page).toHaveURL('/login')

  // Direct visit to /reset-password without OTP verification is blocked cleanly
  await page.goto('/reset-password')
  await expect(page.getByRole('alert')).toContainText('OTP verification is required')
  await expect(page).toHaveURL('/reset-password')

  // Register Company -> automatic login to /company/dashboard -> sign out
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.goto('/register')
  await page.getByRole('radio', { name: 'company' }).click()
  await page.getByLabel('Company name').fill(`OTP Co ${tag}`)
  await page.getByLabel('Contact person').fill('Ananya Rao')
  await page.getByLabel('Business email').fill(email)
  await page.getByLabel('Phone number').fill('+919800004455')
  await page.getByLabel('Company address').fill('Jubilee Hills, Hyderabad')
  await page.getByLabel('Business type').fill('Logistics')
  await page.getByLabel('Password', { exact: true }).fill(oldPw)
  await page.getByLabel('Confirm password', { exact: true }).fill(oldPw)
  await page.getByRole('checkbox', { name: /Terms of Use/i }).check()
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL('/company/dashboard')
  await expect(page.locator('.notice')).toContainText('Account created successfully. Welcome to Warehouse Intelligence!')
  await page.getByLabel('Account menu').click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL('/login')

  // Forgot Password -> Step 1: Enter Gmail -> Send OTP -> Step 2: Verify OTP
  await page.getByRole('tab', { name: 'Company' }).click()
  await page.getByRole('link', { name: 'Forgot Password?' }).click()
  await expect(page).toHaveURL('/forgot-password')
  await page.getByLabel('Registered Gmail address').fill(`  ${email.toUpperCase()}  `)
  await page.getByRole('button', { name: 'Send OTP' }).click()
  await expect(page).toHaveURL('/verify-otp')
  await expect(page.getByRole('heading', { name: 'Verify Your Email' })).toBeVisible()
  await expect(page.getByRole('button', { name: /Resend OTP \(/ })).toBeDisabled()

  let realOtp
  await expect.poll(async () => {
    const otpRes = await page.request.get(`http://127.0.0.1:8001/__test__/last-otp?email=${encodeURIComponent(email)}`)
    realOtp = (await otpRes.json()).otp
    return typeof realOtp === 'string' && /^\d{6}$/.test(realOtp)
  }).toBe(true)

  // Invalid OTP rejected cleanly
  const wrongOtp = realOtp === '000000' ? '999999' : '000000'
  for (let i = 0; i < 6; i++) {
    await page.getByLabel(`OTP digit ${i + 1}`).fill(wrongOtp[i])
  }
  await page.getByRole('button', { name: 'Verify OTP' }).click()
  await expect(page.getByRole('alert')).toContainText('Invalid verification code')

  // Keyboard navigation + full OTP entry into 6 boxes -> /reset-password
  const box1 = page.getByLabel('OTP digit 1')
  await box1.focus()
  await page.keyboard.press('Backspace')
  for (let i = 0; i < 6; i++) {
    await page.getByLabel(`OTP digit ${i + 1}`).fill(realOtp[i])
  }
  await page.getByRole('button', { name: 'Verify OTP' }).click()
  await expect(page.getByRole('heading', { name: 'Create New Password' })).toBeVisible()
  expect(await page.evaluate(() => location.href === location.origin + '/reset-password')).toBe(true)

  // Weak/mismatch checks then valid Reset Password
  await page.getByLabel('New Password', { exact: true }).fill('weak')
  await page.getByLabel('Confirm Password', { exact: true }).fill('weak')
  await page.getByRole('button', { name: 'Reset Password' }).click()
  await expect(page.getByRole('alert')).toContainText('at least 8 characters')

  await page.getByLabel('New Password', { exact: true }).fill(newPw)
  await page.getByLabel('Confirm Password', { exact: true }).fill(newPw + '!')
  await page.getByRole('button', { name: 'Reset Password' }).click()
  await expect(page.getByRole('alert')).toHaveText('Passwords do not match.')

  await page.getByLabel('Confirm Password', { exact: true }).fill(newPw)
  await page.getByRole('button', { name: 'Reset Password' }).click()
  await expect(page).toHaveURL('/login')
  await expect(page.getByRole('status')).toContainText('reset successfully')

  // Old password fails, new password succeeds cleanly
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(oldPw)
  await page.getByRole('button', { name: 'Sign In' }).click()
  await expect(page.getByRole('alert')).toContainText('incorrect')

  await page.getByLabel('Password', { exact: true }).fill(newPw)
  await page.getByRole('button', { name: 'Sign In' }).click()
  await expect(page).toHaveURL('/dashboard/company')
})

test('Unavailable account service keeps protected data closed', async ({ page }) => {
  await page.route('**/auth/me', route => route.abort())
  await page.goto('/dashboard/warehouse')
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByRole('alert')).toContainText('Account service unavailable')
  await expect(page.locator('.sidebar')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Google' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Microsoft' })).toHaveCount(0)
})

test('Incomplete login response leaves the dashboard closed', async ({ page }) => {
  await page.goto('/login')
  await page.getByRole('tab', { name: 'Company' }).click()
  await page.getByLabel('Email address').fill('incomplete.user@gmail.com')
  await page.getByLabel('Password', { exact: true }).fill(randomBytes(24).toString('base64url'))
  await page.route('**/auth/login', route => route.fulfill({ status: 200, json: {} }))
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('alert')).toContainText('did not confirm')
  await expect(page).toHaveURL('/login')
  await expect(page.locator('.sidebar')).toHaveCount(0)
})

test('Role selection persists through keyboard navigation, reload and registration', async ({ page }) => {
  await page.goto('/login')
  const tabs = page.getByRole('tab')
  await expect(tabs).toHaveCount(3)
  const showcase = page.getByRole('complementary')
  await expect(showcase.locator('.brand')).toContainText('Warehouse Intelligence')
  await expect(showcase.getByText('Sample warehouse performance')).toBeVisible()
  await expect(page.locator('.auth-form .brand')).toBeVisible()
  await expect(tabs.first()).toHaveAttribute('aria-selected', 'true')
  await tabs.first().press('ArrowRight')
  await expect(page.getByRole('tabpanel', { name: 'Company' })).toBeVisible()
  await tabs.nth(1).press('End')
  await expect(tabs.last()).toBeFocused()
  await page.reload()
  await expect(page.getByRole('tabpanel', { name: 'Supplier' })).toBeVisible()
  await page.getByRole('link', { name: 'Create an account' }).click()
  await expect(page.getByRole('radio', { name: 'Supplier' })).toBeChecked()
  await expect(showcase.getByText('Sample warehouse performance')).toBeVisible()
  await expect(page.getByRole('checkbox', { name: /Terms of Use/i })).not.toBeChecked()
  await page.getByRole('button', { name: 'Terms of Use' }).click()
  await expect(page.getByRole('dialog')).toContainText('credentials private')
  await page.getByRole('button', { name: 'Return to registration' }).click()
  await expect(page.getByRole('checkbox')).not.toBeChecked()
  await page.setViewportSize({ width: 320, height: 640 })
  for (const name of ['Warehouse', 'Company', 'Supplier']) {
    const choice = page.getByRole('radio', { name })
    await choice.click()
    await expect(choice).toBeChecked()
    await expect(page.locator('.auth-type:has(input:checked)')).toHaveCSS('background-image', /linear-gradient/)
    await expect(page.getByRole('form', { name: name + ' registration' })).toBeVisible()
    expect(await page.evaluate(() => document.body.scrollWidth <= window.innerWidth)).toBe(true)
  }
  await page.getByRole('link', { name: 'Sign in' }).click()
  await expect(tabs.last()).toHaveAttribute('aria-selected', 'true')
  await tabs.last().press('ArrowRight')
  await expect(tabs.first()).toHaveAttribute('aria-selected', 'true')
  await page.getByLabel('Password', { exact: true }).fill('visibility check')
  await page.getByRole('button', { name: 'Show password' }).click()
  await expect(page.getByLabel('Password', { exact: true })).toHaveAttribute('type', 'text')
  await page.getByRole('button', { name: 'Hide password' }).click()
  await expect(page.getByLabel('Password', { exact: true })).toHaveAttribute('type', 'password')
  await page.getByLabel('Password', { exact: true }).clear()
  await page.getByRole('heading', { name: 'Welcome Back' }).click()
  for (const [width, height] of [[320, 640], [768, 1024], [912, 768], [1440, 900]]) {
    await page.setViewportSize({ width, height })
    const artwork = page.getByRole('img', { name: /Distribution centre/ })
    await expect(artwork).toBeVisible()
    await expect.poll(() => artwork.evaluate(img => img.naturalWidth)).toBeGreaterThan(0)
    expect(await page.evaluate(() => document.body.scrollWidth <= window.innerWidth)).toBe(true)
    if (width > 900) expect(await page.evaluate(() => document.body.scrollHeight <= window.innerHeight)).toBe(true)
    await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible()
    await page.screenshot({ path: test.info().outputPath('login-' + width + '.png'), fullPage: true })
  }
})

let registeredProvider
for (const role of ['warehouse', 'company', 'supplier']) {
  test(`${role} registration, login, dashboard and logout`, async ({ page, context }) => {
    const warehouse = role === 'warehouse'
    if (warehouse) test.slow()
    const email = 'test.' + randomBytes(6).toString('hex') + '@gmail.com'
    const organization = 'Avenstra ' + role
    const address = '18 Industrial Estate, Chennai, Tamil Nadu 600032'
    const detail = { warehouse: '1250.25 m²', company: 'Manufacturing', supplier: 'Packaging, Labels' }[role]
    const password = 'Wi@9' + randomBytes(6).toString('base64url') + '!'
    if (role === 'supplier') await page.setViewportSize({ width: 375, height: 812 })
    await page.goto('/dashboard/warehouse')
    await expect(page).toHaveURL(/\/login$/)
    await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible()
    await page.getByRole('tab', { name: role }).click()
    await page.getByRole('link', { name: 'Forgot Password?' }).click()
    await expect(page).toHaveURL('/forgot-password')
    await expect(page.getByRole('heading', { name: 'Forgot Password' })).toBeVisible()
    await page.reload()
    await page.getByRole('link', { name: 'Back to Login' }).click()
    await expect(page.getByRole('tab', { selected: true })).toHaveText(new RegExp(role, 'i'))
    await page.screenshot({ path: test.info().outputPath('login.png'), fullPage: true })
    await page.getByRole('link', { name: 'Create an account' }).click()
    const choice = page.getByRole('radio', { name: role })
    await choice.click()
    await expect(choice).toBeChecked()
    await expect(page.getByRole('radio')).toHaveCount(3)
    await expect(page.locator('.auth-type:has(input:checked)')).toHaveCSS('background-image', /linear-gradient/)
    await expect(page.getByRole('form', { name: role + ' registration' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Create your account' })).toBeVisible()
    await page.screenshot({ path: test.info().outputPath('registration.png'), fullPage: true })
    expect(await page.evaluate(() => document.body.scrollWidth <= window.innerWidth)).toBeTruthy()
    await page.getByLabel(role === 'supplier' ? 'Supplier/business name' : role + ' name').fill(organization)
    await page.getByLabel(warehouse ? 'Owner/administrator name' : 'Contact person').fill('Kavya Rao')
    await page.getByLabel('Business email').fill(email)
    await page.getByLabel('Phone number').fill('+91 90000 00000')
    await page.getByLabel(role + ' address').fill(address)
    const terms = page.getByRole('checkbox', { name: /Terms of Use/i })
    await expect(terms).toHaveJSProperty('required', true)
    await terms.check()
    if (warehouse) {
      await page.getByLabel('Warehouse capacity').fill('1250.25')
    } else if (role === 'company') {
      await page.getByLabel('Business type').fill(detail)
    } else {
      await page.getByLabel('Product categories').fill('Packaging, packaging')
      await page.getByLabel('Password', { exact: true }).fill(password)
      await page.getByLabel('Confirm password', { exact: true }).fill(password)
      await page.getByRole('button', { name: 'Create account' }).click()
      await expect(page.getByRole('alert')).toContainText('distinct categories')
      await page.getByLabel('Product categories').fill(detail)
    }
    for (const name of ['password', 'confirm password']) {
      await page.getByRole('button', { name: 'Show ' + name, exact: true }).click()
      await expect(page.getByLabel(new RegExp('^' + name + '$', 'i'))).toHaveAttribute('type', 'text')
      await page.getByRole('button', { name: 'Hide ' + name, exact: true }).click()
    }
    await page.getByLabel('Password', { exact: true }).fill(password.slice(0, 7))
    await page.getByLabel('Confirm password', { exact: true }).fill(password.slice(0, 7))
    await page.getByRole('button', { name: 'Create account' }).click()
    await expect(page.getByRole('alert')).toContainText('at least 8 characters')
    await page.getByLabel('Password', { exact: true }).fill(password)
    await page.getByLabel('Confirm password', { exact: true }).fill(password + 'x')
    await page.getByRole('button', { name: 'Create account' }).click()
    await expect(page.getByRole('alert')).toHaveText('Passwords do not match.')
    await page.getByLabel('Confirm password', { exact: true }).fill(password)
    const submit = page.getByRole('button', { name: 'Create account' })
    await terms.uncheck()
    await submit.click()
    await expect(terms).toBeFocused()
    await expect(page).toHaveURL('/register')
    await terms.check()
    if (role === 'company') {
      await page.route('**/auth/register', route => route.abort(), { times: 1 })
      await submit.click()
      await expect(page.getByRole('alert')).toContainText('Could not reach')
      await expect(page).toHaveURL('/register')
    } else if (role === 'supplier') {
      await page.route('**/auth/register', route => route.fulfill({ status: 201, json: {} }), { times: 1 })
      await submit.click()
      await expect(page.getByRole('alert')).toContainText('could not be confirmed')
      await expect(page).toHaveURL('/register')
    }
    const registration = Promise.withResolvers()
    await page.route('**/auth/register', async route => {
      await registration.promise
      await continueTestRequest(route)
    }, { times: 1 })
    try {
      await submit.click()
      await expect(page.getByRole('button', { name: 'Creating account' })).toBeDisabled()
      await expect(page.getByRole('radio', { disabled: true })).toHaveCount(3)
    } finally {
      registration.resolve()
    }
    await expect(page).toHaveURL('/' + role + '/dashboard')
    await expect(page.locator('.notice')).toContainText('Account created successfully. Welcome to Warehouse Intelligence!')
    await page.getByRole('button', { name: 'Account menu' }).click()
    await page.getByRole('button', { name: 'Sign out' }).click()
    await expect(page).toHaveURL('/login')
    await page.getByRole('tab', { name: role }).click()
    await expect(page.getByRole('tab', { selected: true })).toHaveText(new RegExp(role, 'i'))
    await page.getByLabel('Email address').fill(email)
    if (!warehouse) {
      await page.getByLabel('Password', { exact: true }).fill(password + 'x')
      await page.getByRole('button', { name: 'Sign in' }).click()
      await expect(page.getByRole('alert')).toContainText('incorrect')
      await expect(page.getByRole('tab', { selected: true })).toHaveText(new RegExp(role, 'i'))
    }
    await page.getByLabel('Password', { exact: true }).fill(password)
    if (role === 'company') {
      await page.getByRole('tab', { name: 'Warehouse' }).click()
      await page.getByRole('button', { name: 'Sign in' }).click()
      await expect(page.getByRole('alert')).toContainText('another role')
      await expect(page.getByRole('tab', { name: 'Warehouse' })).toHaveAttribute('aria-selected', 'true')
      await page.getByRole('tab', { name: 'Company' }).click()
    }
    await page.getByLabel('Remember me').check()
    // Hold the real request while checking the selected role, then use the rollback API.
    const pending = Promise.withResolvers()
    await page.route('**/auth/login', async route => {
      await pending.promise
      await continueTestRequest(route)
    }, { times: 1 })
    try {
      await page.getByRole('button', { name: 'Sign in' }).click()
      await expect(page.getByRole('button', { name: new RegExp('Signing in to ' + role, 'i') })).toBeVisible()
      await expect(page.getByRole('tab', { selected: true })).toHaveText(new RegExp(role, 'i'))
      await expect(page.getByRole('tab', { disabled: true })).toHaveCount(3)
    } finally {
      pending.resolve()
    }
    await expect(page).toHaveURL('/dashboard/' + role)
    await expect(page.locator('.notice')).toContainText('Signed in successfully')
    const originalViewport = page.viewportSize()
    for (const width of [375, 768, 1366, 1920]) {
      await page.setViewportSize({ width, height: 900 })
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      await expect.poll(() => page.evaluate(() =>
        document.documentElement.scrollWidth <= innerWidth
      ), { message: role + ' dashboard fits ' + width }).toBe(true)
    }
    await page.setViewportSize(originalViewport)
    await inspectPortal(page, role, registeredProvider)
    if (role === 'company' && registeredProvider) {
      const admin = await context.browser().newPage({ baseURL: test.info().project.use.baseURL })
      try {
        await admin.context().route('**/api/v1/**', continueTestRequest)
        await admin.goto('/login')
        await admin.getByLabel('Email address').fill(registeredProvider.email)
        await admin.getByLabel('Password', { exact: true }).fill(registeredProvider.password)
        await admin.getByRole('button', { name: 'Sign in' }).click()
        await expect(admin).toHaveURL('/dashboard/warehouse')
        await inspectHandoff(page, admin)
      } finally {
        await admin.close()
      }
    }
    if (role === 'company') await page.goto('/dashboard/company')
    await page.reload()
    if (warehouse) {
      await expect(page.getByRole('heading', { name: 'Warehouse Owner Dashboard', exact: true })).toBeVisible()
    } else if (role === 'supplier') {
      await expect(page.getByRole('heading', { name: 'System Overview' })).toBeVisible()
      await page.getByRole('button', { name: 'Refresh Status' }).click()
      await expect(page.getByText('SYSTEM OPERATIONAL')).toBeVisible()
    } else {
      await expect(page.getByRole('heading', { name: 'Company Dashboard', exact: true })).toBeVisible()
    }
    await page.goto('/dashboard/' + role + '/profile')
    for (const value of [organization, address, detail, '+919000000000']) {
      await expect(page.locator('.profile-fields')).toContainText(value)
    }
    await page.goto(warehouse ? '/dashboard/company' : '/dashboard/warehouse')
    await expect(page).toHaveURL('/dashboard/' + role)
    if (!warehouse) {
      await page.goto('/warehouse/location-planning/population')
      await expect(page).toHaveURL('/dashboard/' + role)
      for (const suffix of ['', '/details']) {
        await page.goto('/warehouse/location-planning/demand' + suffix)
        await expect(page).toHaveURL('/dashboard/' + role)
      }
    }
    await page.getByRole('button', { name: 'Account menu' }).click()
    await expect(page.getByText(email)).toBeVisible()
    const secondTab = await context.newPage()
    await secondTab.goto('/dashboard')
    await expect(secondTab).toHaveURL('/dashboard/' + role)
    await page.getByRole('button', { name: 'Sign out' }).click()
    await expect(page).toHaveURL('/login')
    await expect(secondTab).toHaveURL('/login')
    await page.goto('/warehouse/location-planning/population')
    await expect(page).toHaveURL('/login')
    await page.goto('/warehouse/location-planning/demand/details')
    await expect(page).toHaveURL('/login')
    await page.goto('/dashboard/' + role)
    await expect(page).toHaveURL('/login')
    await expect(page.getByLabel('Email address')).toHaveValue(email)
    await page.clock.install()
    await expect(page.getByRole('tab', { selected: true })).toHaveText(new RegExp(role, 'i'))
    await page.getByLabel('Email address').fill(email)
    await page.getByLabel('Password', { exact: true }).fill(password)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page.getByRole('heading', { name: new RegExp(warehouse ? 'Warehouse Owner Dashboard' : role + ' dashboard', 'i') })).toBeVisible()
    await page.clock.fastForward('31:00')
    await expect(page).toHaveURL('/dashboard/' + role)
    await page.reload()
    await expect(page.getByRole('heading', { name: new RegExp(warehouse ? 'Warehouse Owner Dashboard' : role + ' dashboard', 'i') })).toBeVisible()
    await page.getByRole('button', { name: 'Account menu' }).click()
    await page.getByRole('button', { name: 'Sign out' }).click()
    await expect(page).toHaveURL('/login')
    await expect(secondTab).toHaveURL('/login')
    if (warehouse) registeredProvider = { email, password }
  })
}
