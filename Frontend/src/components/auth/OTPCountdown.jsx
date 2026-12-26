import { Clock } from 'lucide-react'

function formatSeconds(sec) {
  const s = Math.max(0, Math.floor(sec))
  const mm = String(Math.floor(s / 60)).padStart(2, '0')
  const ss = String(s % 60).padStart(2, '0')
  return `${mm}:${ss}`
}

export default function OTPCountdown({ expiresLeft = 0, cooldownLeft = 0 }) {
  const expired = expiresLeft <= 0
  return (
    <div className="otp-meta" role="status" aria-live="polite">
      <span className={expired ? 'expired' : ''}>
        <Clock size={14} aria-hidden="true" />{' '}
        {expired ? 'Code expired — resend to get a new code' : `Code expires in ${formatSeconds(expiresLeft)}`}
      </span>
      {cooldownLeft > 0 && (
        <small>Resend in {cooldownLeft}s</small>
      )}
    </div>
  )
}
