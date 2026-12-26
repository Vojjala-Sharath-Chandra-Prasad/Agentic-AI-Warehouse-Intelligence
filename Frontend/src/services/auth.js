import api from './api'

class AccountResponseError extends Error {}

function confirmedProfile(user) {
  return Number.isSafeInteger(user?.id) && user.id > 0 &&
    ['warehouse', 'company', 'supplier'].includes(user.role) && user.is_active === true &&
    typeof user.email === 'string' && user.email.includes('@') &&
    typeof user.full_name === 'string' && user.full_name.trim().length > 0
}

function confirmedSession(data) {
  return confirmedProfile(data?.user) &&
    (data.expires_at === null || Date.parse(data.expires_at) > Date.now())
}

export async function register(fields) {
  const { status, data } = await api.post('/auth/register', fields)
  if (status !== 201 || !confirmedSession(data)) {
    throw new AccountResponseError('Registration could not be confirmed. Check your account before retrying.')
  }
  try {
    const session = await getSession()
    if (session.user.id !== data.user.id || session.user.role !== data.user.role) {
      throw new AccountResponseError('Your session changed. Please sign in again.')
    }
    return session
  } catch (error) {
    if (error.response?.status === 401) {
      throw new AccountResponseError('Allow cookies for this site and sign in again.')
    }
    throw error
  }
}

export async function signIn(credentials, selectedRole) {
  const { status, data } = await api.post('/auth/login', { ...credentials, account_type: selectedRole })
  if (status !== 200 || !confirmedSession(data)) {
    throw new AccountResponseError('The server did not confirm your sign-in.')
  }
  if (data.user.role !== selectedRole) {
    await signOut()
    throw new AccountResponseError('This account belongs to another role. Select the correct role and try again.')
  }
  // Verify the browser accepted the session cookie before showing protected UI.
  try {
    const session = await getSession()
    if (session.user.role !== selectedRole || session.user.id !== data.user.id) {
      throw new AccountResponseError('Your session changed. Please sign in again.')
    }
    return session
  } catch (error) {
    if (error.response?.status === 401) {
      throw new AccountResponseError('Allow cookies for this site and sign in again.')
    }
    throw error
  }
}

export async function getSession(signal) {
  const response = await api.get('/auth/me', { signal })
  if (!confirmedSession(response.data)) throw new AccountResponseError('Could not verify your session.')
  return response.data
}

export async function signOut() {
  await api.post('/auth/logout')
}

export async function forgotPassword(email) {
  const { data } = await api.post('/auth/forgot-password', { email }, { timeout: 30000 })
  return data
}

export async function verifyOtp(email, otp) {
  const { data } = await api.post('/auth/verify-otp', { email, otp })
  if (typeof data?.reset_token !== 'string' || !data.reset_token) {
    throw new AccountResponseError('Could not verify code cleanly. Please try again.')
  }
  return data
}

export async function resendOtp(email) {
  const { data } = await api.post('/auth/resend-otp', { email }, { timeout: 30000 })
  return data
}

export async function resetPassword(payload) {
  const { data } = await api.post('/auth/reset-password', payload)
  return data
}

export function authError(error) {
  if (error instanceof AccountResponseError) return error.message
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg)
  if (error?.response?.status === 422) return 'Check your details and try again.'
  if (error?.response?.status >= 500) {
    return 'Could not reach the account service. Ensure the backend is running on port 8000 and try again.'
  }
  return 'Could not reach the account service. Check your connection and try again.'
}
