import { useState } from 'react'
import { Mail } from 'lucide-react'
import { GMAIL_VALIDATION_MSG, isValidGmail } from './validation'

export default function GmailInput({
  id = 'email',
  name = 'email',
  label = 'Gmail address',
  defaultValue = '',
  value: controlledValue,
  onValueChange,
  placeholder = 'yourname@gmail.com',
  autoComplete = 'email',
  required = true,
  disabled = false,
  externalError = '',
}) {
  const isControlled = controlledValue !== undefined
  const [internalVal, setInternalVal] = useState(defaultValue)
  const [touched, setTouched] = useState(false)
  const currentValue = isControlled ? controlledValue : internalVal

  const trimmed = String(currentValue || '').trim()
  const invalid = Boolean(trimmed) && !isValidGmail(trimmed)
  const inlineError = (touched || trimmed.includes('@') || (trimmed.length >= 6 && trimmed.toLowerCase().includes('gmail'))) && invalid
    ? GMAIL_VALIDATION_MSG
    : ''
  const shownError = externalError || inlineError

  function handleChange(e) {
    const next = e.target.value
    if (!isControlled) setInternalVal(next)
    onValueChange?.(next)
  }

  function handleBlur() {
    setTouched(true)
    const stripped = String(currentValue || '').trim()
    if (stripped !== currentValue) {
      if (!isControlled) setInternalVal(stripped)
      onValueChange?.(stripped)
    }
  }

  return (
    <div className="auth-field">
      <label htmlFor={id}>{label}</label>
      <div className={`auth-input${shownError ? ' invalid' : ''}`}>
        <Mail size={17} aria-hidden="true" />
        <input
          id={id}
          name={name}
          type="email"
          value={currentValue}
          onChange={handleChange}
          onBlur={handleBlur}
          placeholder={placeholder}
          autoComplete={autoComplete}
          maxLength={254}
          required={required}
          disabled={disabled}
          aria-invalid={Boolean(shownError)}
          aria-describedby={shownError ? `${id}-error` : undefined}
        />
      </div>
      {shownError && (
        <p className="auth-field-error" id={`${id}-error`} role="alert">
          {shownError}
        </p>
      )}
    </div>
  )
}
