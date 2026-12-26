import { useState } from 'react'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { Link, useLocation, useNavigate, useOutletContext } from 'react-router-dom'
import AuthLayout from '../../layouts/AuthLayout'
import { PasswordField } from '../../components/auth/Field'
import PasswordRequirements from '../../components/auth/PasswordRequirements'
import PasswordStrength from '../../components/auth/PasswordStrength'
import { isStrongPassword } from '../../components/auth/validation'
import { authError, resetPassword } from '../../services/auth'

export default function ResetPassword() {
  const { state } = useLocation()
  const navigate = useNavigate()
  const { verification } = useOutletContext()
  const resetToken = verification?.key === state?.verificationKey ? verification?.token : null
  const selectedRole = state?.selectedRole || null

  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (!resetToken) {
    return (
      <AuthLayout
        title="Create New Password"
        subtitle="Verify your registered Gmail with a 6-digit OTP first."
      >
        <p className="auth-error" role="alert">
          OTP verification is required before resetting your password.
        </p>
        <Link className="auth-submit" to="/forgot-password" state={{ selectedRole }}>
          Verify Gmail with OTP <ArrowRight size={17} />
        </Link>
        <p className="auth-link">
          <Link to="/login" state={{ selectedRole }} className="inline-flex items-center gap-1">
            <ArrowLeft size={15} /> Back to Login
          </Link>
        </p>
      </AuthLayout>
    )
  }

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    if (!isStrongPassword(newPassword)) {
      setError('Password must be at least 8 characters and include uppercase, lowercase, number, and special character.')
      return
    }
    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }
    setError('')
    setBusy(true)
    try {
      const res = await resetPassword({
        reset_token: resetToken,
        new_password: newPassword,
        confirm_password: confirmPassword,
      })
      navigate('/login', {
        replace: true,
        state: {
          selectedRole,
          email: verification.email,
          resetSuccess: res.message || 'Your password has been reset successfully. Please sign in using your new password.',
        },
      })
    } catch (err) {
      setError(authError(err))
      setBusy(false)
    }
  }

  return (
    <AuthLayout
      title="Create New Password"
      subtitle="Choose a strong new password for your Warehouse Intelligence account."
    >
      <form onSubmit={submit} aria-busy={busy} noValidate>
        <PasswordField
          label="New Password"
          name="new_password"
          creating
          value={newPassword}
          onChange={e => setNewPassword(e.target.value)}
          placeholder="Enter your new password"
        />
        <PasswordField
          label="Confirm Password"
          name="confirm_password"
          creating
          value={confirmPassword}
          onChange={e => setConfirmPassword(e.target.value)}
          placeholder="Confirm your new password"
        />
        <PasswordStrength password={newPassword} />
        <PasswordRequirements password={newPassword} confirmPassword={confirmPassword} />
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button className="auth-submit" type="submit" disabled={busy}>
          {busy ? 'Resetting Password…' : 'Reset Password'} <ArrowRight size={17} />
        </button>
      </form>
      <p className="auth-link">
        <Link to="/login" state={{ selectedRole }} className="inline-flex items-center gap-1">
          <ArrowLeft size={15} /> Back to Login
        </Link>
      </p>
    </AuthLayout>
  )
}
