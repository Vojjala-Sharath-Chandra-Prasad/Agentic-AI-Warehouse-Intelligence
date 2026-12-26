import { useState } from 'react'
import { ArrowLeft, Send } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import AuthLayout from '../../layouts/AuthLayout'
import GmailInput from '../../components/auth/GmailInput'
import { GMAIL_VALIDATION_MSG, isValidGmail, normalizeGmail } from '../../components/auth/validation'
import { authError, forgotPassword } from '../../services/auth'
import { labels } from '../../routes/portals'

export default function ForgotPassword() {
  const { state } = useLocation()
  const navigate = useNavigate()
  const role = Object.hasOwn(labels, state?.selectedRole) ? state.selectedRole : null
  const [email, setEmail] = useState(state?.email || '')
  const [emailError, setEmailError] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const cleaned = normalizeGmail(email)
    setEmail(cleaned)
    if (!isValidGmail(cleaned)) {
      setEmailError(GMAIL_VALIDATION_MSG)
      return
    }
    setEmailError('')
    setError('')
    setBusy(true)
    try {
      const res = await forgotPassword(cleaned)
      navigate('/verify-otp', {
        state: {
          email: cleaned,
          selectedRole: role,
          message: res.message,
          expiresInSeconds: res.expires_in_seconds || 300,
          cooldownSeconds: res.cooldown_seconds || 60,
        },
      })
    } catch (err) {
      setError(authError(err))
      setBusy(false)
    }
  }

  return (
    <AuthLayout
      title="Forgot Password"
      subtitle="Enter your registered Gmail address to receive a verification code for resetting your password."
    >
      <form onSubmit={submit} aria-busy={busy} noValidate>
        <GmailInput
          label="Registered Gmail address"
          name="email"
          value={email}
          onValueChange={val => { setEmail(val); if (emailError) setEmailError('') }}
          autoComplete="email"
          disabled={busy}
          externalError={emailError}
        />
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button className="auth-submit" type="submit" disabled={busy}>
          {busy ? 'Sending Verification Code…' : 'Send OTP'} <Send size={16} />
        </button>
      </form>
      <p className="auth-link">
        <Link to="/login" state={{ selectedRole: role }} className="inline-flex items-center gap-1">
          <ArrowLeft size={15} /> Back to Login
        </Link>
      </p>
    </AuthLayout>
  )
}
