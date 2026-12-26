import { useState } from 'react'

export default function Editor({ fields, initial = {}, submit, button }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function save(event) {
    event.preventDefault()
    if (busy) return
    const values = Object.fromEntries(new FormData(event.currentTarget))
    for (const { key, label, min } of fields) {
      values[key] = values[key].trim()
      if (!values[key]) return setError(label + ' is required.')
      if (min !== undefined) values[key] = Number(values[key])
    }
    setBusy(true)
    setError('')
    try {
      setError(await submit(values) || '')
    } catch (error) {
      const detail = error.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Could not confirm the save. Refresh to check your records.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="editor" onSubmit={save}>
      {fields.map(({ key, label, options, min, max, step, multiline, maxLength = 80 }) => (
        <label key={key}>{label}
          {options ? <select defaultValue={initial[key] || ''} name={key} required>
            <option value="" disabled>Choose an option</option>
            {options.map(item => typeof item === 'string' ? <option key={item}>{item}</option>
              : <option key={item.id} value={item.id}>{item.name}</option>)}
          </select> : multiline ? <textarea name={key} defaultValue={initial[key]} rows="3" required maxLength={500} />
            : <input name={key} defaultValue={initial[key]} required type={min === undefined ? 'text' : 'number'}
              min={min} max={max ?? 10000000} step={step} maxLength={maxLength} />}
        </label>
      ))}
      {error && <p className="auth-error" role="alert">{error}</p>}
      <button className="primary" type="submit" disabled={busy}>{busy ? 'Saving…' : button}</button>
    </form>
  )
}
