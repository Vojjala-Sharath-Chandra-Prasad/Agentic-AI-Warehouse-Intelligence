import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, Building2, Truck, Warehouse } from 'lucide-react'
import AuthLayout from '../../layouts/AuthLayout'
import TermsAcceptance from '../../components/auth/TermsAcceptance'
import { PasswordField } from '../../components/auth/Field'
import PasswordRequirements from '../../components/auth/PasswordRequirements'
import PasswordStrength from '../../components/auth/PasswordStrength'
import { GMAIL_VALIDATION_MSG, isStrongPassword, isValidGmail, normalizeGmail } from '../../components/auth/validation'
import { CompanyFields, SupplierFields, WarehouseFields } from '../../components/auth/RegistrationFields'
import { useAuth } from '../../context/auth'
import { authError } from '../../services/auth'

const forms = {
  warehouse: { label: 'Warehouse', icon: Warehouse, fields: WarehouseFields },
  company: { label: 'Company', icon: Building2, fields: CompanyFields },
  supplier: { label: 'Supplier', icon: Truck, fields: SupplierFields },
}

function validate(fields) {
  if (!isValidGmail(fields.email)) {
    return GMAIL_VALIDATION_MSG
  }
  if (fields.organization_name.trim().length < 2 || fields.full_name.trim().length < 2) {
    return 'Enter at least two characters for each name.'
  }
  if (!/^\+?[0-9]{7,15}$/.test(fields.phone)) return 'Enter 7 to 15 phone digits with an optional leading +.'
  if (fields.address.trim().length < 5) return 'Enter a complete address.'
  if (fields.account_type === 'company' && fields.business_type.trim().length < 2) {
    return 'Enter your business type.'
  }
  if (fields.account_type === 'supplier') {
    const categories = fields.product_categories
    if (categories.length > 20 || categories.some(name => !name || name.length > 60) ||
        new Set(categories.map(name => name.toLowerCase())).size !== categories.length) {
      return 'Enter 1 to 20 distinct categories of up to 60 characters each, separated by commas.'
    }
  }
  if (!isStrongPassword(fields.password)) {
    return 'Password must be at least 8 characters and include uppercase, lowercase, number, and special character.'
  }
  if (fields.password !== fields.confirm_password) return 'Passwords do not match.'
  return ''
}

export default function Register() {
  const { registerAccount } = useAuth()
  const navigate = useNavigate()
  const { state } = useLocation()
  const role = Object.hasOwn(forms, state?.role) ? state.role : 'company'
  const Fields = forms[role].fields
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')

  function selectRole(nextRole) {
    setError('')
    navigate('/register', { replace: true, state: { role: nextRole } })
  }

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const formEl = event.currentTarget
    const fields = Object.fromEntries(new FormData(formEl))
    fields.email = normalizeGmail(fields.email)
    fields.phone = String(fields.phone || '').replace(/\s/g, '')
    for (const optKey of ['city', 'state', 'postal_code', 'country', 'google_place_id']) {
      if (!fields[optKey]) delete fields[optKey]
    }
    if (fields.latitude && fields.longitude) {
      fields.latitude = Number(fields.latitude)
      fields.longitude = Number(fields.longitude)
    } else {
      delete fields.latitude
      delete fields.longitude
    }
    if (role === 'supplier') {
      fields.product_categories = String(fields.product_categories || '').split(',').map(name => name.trim())
    }
    const problem = validate(fields)
    if (problem) {
      setError(problem)
      return
    }
    if (!formEl.reportValidity()) return
    setError('')
    setBusy(true)
    try {
      const session = await registerAccount(fields)
      const verifiedRole = session.user.role
      navigate(`/${verifiedRole}/dashboard`, { replace: true })
    } catch (err) {
      setError(authError(err))
      setBusy(false)
    }
  }

  return (
    <AuthLayout title="Create your account" subtitle="Choose your account type and enter your details.">
      <form className="registration" onSubmit={submit} aria-label={forms[role].label + ' registration'} aria-busy={busy} noValidate>
        <fieldset disabled={busy}>
          <legend className="sr-only">Account type</legend>
          <div className="auth-types">
            {Object.entries(forms).map(([type, { label, icon: Icon }]) => (
              <label className="auth-type" key={type}>
                <input type="radio" name="account_type" value={type} checked={type === role}
                  onChange={() => selectRole(type)} />
                <Icon size={17} aria-hidden="true" /> {label}
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset className="registration-fields" key={role} disabled={busy}>
          <Fields />
          <div>
            <div className="auth-pair">
              <PasswordField creating value={password} onChange={e => setPassword(e.target.value)} />
              <PasswordField name="confirm_password" label="Confirm password" creating
                value={confirmPassword} onChange={e => setConfirmPassword(e.target.value)} />
            </div>
            <p className="auth-hint" id="password-help">Use at least 8 characters with uppercase, lowercase, number, and special character.</p>
            <PasswordStrength password={password} />
            <PasswordRequirements password={password} confirmPassword={confirmPassword} />
          </div>
          <TermsAcceptance />
        </fieldset>
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button className="auth-submit" type="submit" disabled={busy}>
          {busy ? 'Creating account…' : 'Create account'} <ArrowRight size={18} />
        </button>
      </form>
      <p className="auth-link">Already have an account? <Link to="/login" state={{ selectedRole: role }}>Sign in</Link></p>
    </AuthLayout>
  )
}
