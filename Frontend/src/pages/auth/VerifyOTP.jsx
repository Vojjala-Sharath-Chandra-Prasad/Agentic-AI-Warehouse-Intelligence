import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, RotateCw } from 'lucide-react'
import { Link, useLocation, useNavigate, useOutletContext } from 'react-router-dom'
import AuthLayout from '../../layouts/AuthLayout'
import OTPCountdown from '../../components/auth/OTPCountdown'
import OTPInput from '../../components/auth/OTPInput'
import { authError, resendOtp, verifyOtp } from '../../services/auth'

function maskGmail(email = '') {
  const [local, domain] = String(email).split('@')
  if (!local || !domain) return email
  if (local.length <= 2) return `${local[0]}*@${domain}`
  return `${local.slice(0, 2)}${'*'.repeat(Math.min(6, Math.max(2, local.length - 3)))}${local.slice(-1)}@${domain}`
}

export default function VerifyOTP() {
  const { state, key } = useLocation()
  const { setVerification } = useOutletContext()
  const navigate = useNavigate()
  const email = state?.email || ''
  const selectedRole = state?.selectedRole || null

  const [otp, setOtp] = useState('')
  const [notice, setNotice] = useState(state?.message || '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [resending, setResending] = useState(false)
  const [expiresLeft, setExpiresLeft] = useState(state?.expiresInSeconds ?? 300)
  const [cooldownLeft, setCooldownLeft] = useState(state?.cooldownSeconds ?? 60)

  useEffect(() => {
    if (!email) return
    const timer = window.setInterval(() => {
      setExpiresLeft(s => Math.max(0, s - 1))
      setCooldownLeft(s => Math.max(0, s - 1))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [email])

  if (!email) {
    return (
      <AuthLayout
        title="Verify Your Email"
        subtitle="Start from Forgot Password to enter your registered Gmail address."
      >
        <p className="auth-error" role="alert">
          No Gmail address selected for verification.
        </p>
        <Link className="auth-submit" to="/forgot-password">
          Enter Gmail Address <ArrowRight size={17} />
        </Link>
        <p className="auth-link">
          <Link to="/login">Back to Login</Link>
        </p>
      </AuthLayout>
    )
  }

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    if (otp.length !== 6) {
      setError('Enter the 6-digit numeric verification code.')
      return
    }
    setError('')
    setBusy(true)
    try {
      const res = await verifyOtp(email, otp)
      setVerification({ key, email, token: res.reset_token })
      navigate('/reset-password', {
        replace: true,
        state: { verificationKey: key, selectedRole },
      })
    } catch (err) {
      setError(authError(err))
      setBusy(false)
    }
  }

  async function handleResend() {
    if (cooldownLeft > 0 || resending || busy) return
    setError('')
    setResending(true)
    try {
      const res = await resendOtp(email)
      setOtp('')
      setExpiresLeft(res.expires_in_seconds || 300)
      setCooldownLeft(res.cooldown_seconds || 60)
      setNotice(res.message || 'Verification code sent successfully.')
    } catch (err) {
      setError(authError(err))
    } finally {
      setResending(false)
    }
  }

  return (
    <AuthLayout
      title="Verify Your Email"
      subtitle={`Enter the 6-digit verification code sent to ${maskGmail(email)}.`}
    >
      {notice && !error && <p className="auth-success" role="status">{notice}</p>}
      <form onSubmit={submit} aria-busy={busy}>
        <OTPInput value={otp} onChange={setOtp} disabled={busy} />
        <OTPCountdown expiresLeft={expiresLeft} cooldownLeft={cooldownLeft} />
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button className="auth-submit" type="submit" disabled={busy || otp.length !== 6}>
          {busy ? 'Verifying Code…' : 'Verify OTP'} <ArrowRight size={17} />
        </button>
        <button
          type="button"
          className="auth-secondary-btn"
          disabled={cooldownLeft > 0 || resending || busy}
          onClick={handleResend}
        >
          <RotateCw size={15} />
          {resending ? 'Sending…' : cooldownLeft > 0 ? `Resend OTP (${cooldownLeft}s)` : 'Resend OTP'}
        </button>
      </form>
      <div className="auth-actions-row">
        <Link to="/forgot-password" state={{ email, selectedRole }}>Change Email</Link>
        <Link to="/login" state={{ selectedRole }} className="inline-flex items-center gap-1">
          <ArrowLeft size={14} /> Back to Login
        </Link>
      </div>
    </AuthLayout>
  )
}
