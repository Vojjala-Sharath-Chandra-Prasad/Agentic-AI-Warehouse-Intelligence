import { useRef } from 'react'

export default function OTPInput({ value = '', onChange, length = 6, disabled = false }) {
  const refs = useRef([])
  const digits = Array.from({ length }, (_, idx) => value[idx] || '')

  function focusIndex(idx) {
    const target = refs.current[Math.max(0, Math.min(length - 1, idx))]
    if (target) {
      target.focus()
      target.select?.()
    }
  }

  function updateAt(idx, char) {
    const arr = [...digits]
    arr[idx] = char
    onChange(arr.join('').slice(0, length))
  }

  function handleChange(idx, e) {
    const raw = e.target.value.replace(/\D/g, '')
    if (!raw) {
      updateAt(idx, '')
      return
    }
    if (raw.length > 1) {
      const merged = [...digits]
      let cursor = idx
      for (const ch of raw) {
        if (cursor >= length) break
        merged[cursor] = ch
        cursor += 1
      }
      onChange(merged.join('').slice(0, length))
      focusIndex(Math.min(length - 1, cursor))
      return
    }
    updateAt(idx, raw)
    if (idx < length - 1) focusIndex(idx + 1)
  }

  function handleKeyDown(idx, e) {
    if (e.key === 'Backspace') {
      if (digits[idx]) {
        e.preventDefault()
        updateAt(idx, '')
      } else if (idx > 0) {
        e.preventDefault()
        updateAt(idx - 1, '')
        focusIndex(idx - 1)
      }
    } else if (e.key === 'ArrowLeft' && idx > 0) {
      e.preventDefault()
      focusIndex(idx - 1)
    } else if (e.key === 'ArrowRight' && idx < length - 1) {
      e.preventDefault()
      focusIndex(idx + 1)
    } else if (e.key === 'Home') {
      e.preventDefault()
      focusIndex(0)
    } else if (e.key === 'End') {
      e.preventDefault()
      focusIndex(length - 1)
    }
  }

  function handlePaste(idx, e) {
    const pasted = (e.clipboardData?.getData('text') || '').replace(/\D/g, '')
    if (!pasted) return
    e.preventDefault()
    const merged = [...digits]
    const start = pasted.length >= length ? 0 : idx
    let cursor = start
    for (const ch of pasted) {
      if (cursor >= length) break
      merged[cursor] = ch
      cursor += 1
    }
    onChange(merged.join('').slice(0, length))
    focusIndex(Math.min(length - 1, cursor === start ? start : cursor - 1))
  }

  return (
    <div className="otp-grid" role="group" aria-label="6-digit verification code">
      {digits.map((digit, idx) => (
        <input
          key={idx}
          ref={el => { refs.current[idx] = el }}
          type="text"
          inputMode="numeric"
          pattern="[0-9]*"
          maxLength={idx === 0 ? length : 1}
          autoComplete={idx === 0 ? 'one-time-code' : 'off'}
          aria-label={`OTP digit ${idx + 1}`}
          className="otp-box"
          value={digit}
          disabled={disabled}
          onChange={e => handleChange(idx, e)}
          onKeyDown={e => handleKeyDown(idx, e)}
          onPaste={e => handlePaste(idx, e)}
          onFocus={e => e.target.select()}
        />
      ))}
    </div>
  )
}
