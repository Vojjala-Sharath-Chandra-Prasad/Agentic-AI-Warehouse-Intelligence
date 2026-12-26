import { Check, Circle } from 'lucide-react'
import { PASSWORD_RULES } from './validation'

export default function PasswordRequirements({ password = '', confirmPassword }) {
  const showMatch = confirmPassword !== undefined
  const matches = Boolean(password) && password === confirmPassword

  return (
    <ul className="pw-reqs" aria-label="Password requirements">
      {PASSWORD_RULES.map(rule => {
        const ok = rule.test(password)
        return (
          <li key={rule.key} className={ok ? 'met' : ''}>
            {ok ? <Check size={13} aria-hidden="true" /> : <Circle size={13} aria-hidden="true" />}
            <span>{rule.label}</span>
          </li>
        )
      })}
      {showMatch && (
        <li className={matches ? 'met' : ''}>
          {matches ? <Check size={13} aria-hidden="true" /> : <Circle size={13} aria-hidden="true" />}
          <span>Passwords match</span>
        </li>
      )}
    </ul>
  )
}
