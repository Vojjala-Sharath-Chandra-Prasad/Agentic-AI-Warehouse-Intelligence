import { passwordScore } from './validation'

export default function PasswordStrength({ password = '' }) {
  const { score, label, tone } = passwordScore(password)
  return (
    <div className={`pw-strength ${tone}`} aria-live="polite">
      <div className="pw-meter" aria-hidden="true">
        {[1, 2, 3, 4].map(step => (
          <span key={step} className={score >= step ? 'active' : ''} />
        ))}
      </div>
      <small>Password strength: <strong>{label}</strong></small>
    </div>
  )
}
