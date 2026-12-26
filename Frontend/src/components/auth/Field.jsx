import { useState } from 'react'
import { Eye, EyeOff, LockKeyhole } from 'lucide-react'

export function Field({ label, name, icon: Icon, optional = false, children, ...props }) {
  return (
    <div className="auth-field">
      <label htmlFor={name}>{label}{optional && <span> (optional)</span>}</label>
      <div className="auth-input">
        {Icon && <Icon size={17} aria-hidden="true" />}
        <input id={name} name={name} required={!optional} {...props} />
        {children}
      </div>
    </div>
  )
}

export function PasswordField({ label = 'Password', name = 'password', creating = false, ...props }) {
  const [visible, setVisible] = useState(false)
  const Visibility = visible ? EyeOff : Eye

  return (
    <Field name={name} label={label} icon={LockKeyhole}
      type={visible ? 'text' : 'password'}
      autoComplete={creating ? 'new-password' : 'current-password'}
      placeholder={creating ? '' : 'Enter your password'}
      maxLength={256}
      aria-describedby={creating ? 'password-help' : undefined}
      {...props}>
      <button className="auth-toggle" type="button" aria-label={`${visible ? 'Hide' : 'Show'} ${label.toLowerCase()}`}
        onClick={() => setVisible(!visible)}>
        <Visibility size={18} aria-hidden="true" />
      </button>
    </Field>
  )
}
