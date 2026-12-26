import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, Building2, Truck, Warehouse } from 'lucide-react'
import AuthLayout from '../../layouts/AuthLayout'
import { PasswordField } from '../../components/auth/Field'
import GmailInput from '../../components/auth/GmailInput'
import { GMAIL_VALIDATION_MSG, isValidGmail, normalizeGmail } from '../../components/auth/validation'
import { useAuth } from '../../context/auth'
import { authError } from '../../services/auth'

const roles = {
  warehouse: { label: 'Warehouse', icon: Warehouse, subtitle: 'Sign in to manage warehouse operations.' },
  company: { label: 'Company', icon: Building2, subtitle: 'Sign in to track warehouse requests and proposals.' },
  supplier: { label: 'Supplier', icon: Truck, subtitle: 'Sign in to manage supply requests and deliveries.' },
}
const roleNames = Object.keys(roles)
const rememberKey = 'warehouse.signin'

function readPreferences() {
  try {
    const value = JSON.parse(localStorage.getItem(rememberKey))
    if (value && Object.hasOwn(roles, value.role) && typeof value.email === 'string') return value
  } catch { /* Storage can be disabled on shared devices. */ }
  return {}
}

export default function Login() {
  const { login } = useAuth()
  const { state } = useLocation()
  const navigate = useNavigate()
  const [saved] = useState(readPreferences)
  const role = [state?.selectedRole, state?.registeredRole, saved.role].find(name => roleNames.includes(name)) || 'warehouse'
  const [email, setEmail] = useState(state?.registered ? '' : (state?.email || saved.email || ''))
  const [emailError, setEmailError] = useState('')
  const [remember, setRemember] = useState(Boolean(saved.email && !state?.registered))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  function selectRole(name) {
    if (busy || name === role) return
    setError('')
    navigate('/login', { replace: true, state: { ...state, selectedRole: name } })
  }

  function moveTab(event) {
    const index = roleNames.indexOf(role)
    const next = {
      ArrowLeft: (index + roleNames.length - 1) % roleNames.length,
      ArrowRight: (index + 1) % roleNames.length,
      Home: 0,
      End: roleNames.length - 1,
    }[event.key]
    if (next === undefined || busy) return
    event.preventDefault()
    event.currentTarget.querySelectorAll('[role="tab"]')[next].focus()
    selectRole(roleNames[next])
  }

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const cleanedEmail = normalizeGmail(email)
    setEmail(cleanedEmail)
    if (!isValidGmail(cleanedEmail)) {
      setEmailError(GMAIL_VALIDATION_MSG)
      return
    }
    setEmailError('')
    const formData = new FormData(event.currentTarget)
    const credentials = { email: cleanedEmail, password: String(formData.get('password') || '') }
    setError('')
    setBusy(true)
    try {
      await login(credentials, role)
      try {
        if (remember) localStorage.setItem(rememberKey, JSON.stringify({ email: cleanedEmail, role }))
        else localStorage.removeItem(rememberKey)
      } catch { /* A blocked preference should not prevent sign-in. */ }
    } catch (err) {
      setError(authError(err))
      setBusy(false)
    }
  }

  return (
    <AuthLayout title="Welcome Back" subtitle={roles[role].subtitle}>
      <div className="login-roles" role="tablist" aria-label="Account role" onKeyDown={moveTab}>
        {Object.entries(roles).map(([name, { label, icon: Icon }]) => (
          <button key={name} type="button" role="tab" id={'role-' + name} aria-selected={role === name}
            aria-controls="role-login" tabIndex={role === name ? 0 : -1} disabled={busy}
            onClick={() => selectRole(name)}>
            <Icon size={17} aria-hidden="true" /> {label}
          </button>
        ))}
      </div>
      {state?.resetSuccess && !error && (
        <p className="auth-success" role="status">{state.resetSuccess}</p>
      )}
      {state?.registered && role === state.registeredRole && !error && (
        <p className="auth-success" role="status">Account created. Sign in to your {roles[role].label} workspace.</p>
      )}
      <form onSubmit={submit} id="role-login" role="tabpanel" aria-labelledby={'role-' + role} aria-busy={busy} noValidate>
        <GmailInput
          label="Email address"
          name="email"
          value={email}
          onValueChange={val => { setEmail(val); if (emailError) setEmailError('') }}
          autoComplete="username"
          placeholder="Enter your Gmail address"
          disabled={busy}
          externalError={emailError}
        />
        <PasswordField />
        <div className="auth-options">
          <label title="Remember only your email and role on this device">
            <input type="checkbox" checked={remember} onChange={event => setRemember(event.target.checked)} />
            Remember Me
          </label>
          <Link to="/forgot-password" state={{ selectedRole: role }}>Forgot Password?</Link>
        </div>
        {remember && <small className="auth-hint">Remember my email and role after I sign out.</small>}
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button className="auth-submit" type="submit" disabled={busy}>
          {busy ? `Signing in to ${roles[role].label}…` : 'Sign In'} <ArrowRight size={18} />
        </button>
      </form>
      <p className="auth-link">New to the platform? <Link to="/register" state={{ role }}>Create an account</Link></p>
    </AuthLayout>
  )
}
