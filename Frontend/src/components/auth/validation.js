export const GMAIL_VALIDATION_MSG = 'Please enter a valid Gmail address ending with @gmail.com.'

export function normalizeGmail(value) {
  return String(value || '').trim().toLowerCase()
}

export function isValidGmail(value) {
  const cleaned = normalizeGmail(value)
  if (!cleaned || cleaned.length > 254 || cleaned.includes(' ')) return false
  const parts = cleaned.split('@')
  if (parts.length !== 2) return false
  const [local, domain] = parts
  if (domain !== 'gmail.com') return false
  if (!local || local.length > 64 || local.startsWith('.') || local.endsWith('.') || local.includes('..')) {
    return false
  }
  return /^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+$/.test(local)
}

export const PASSWORD_RULES = [
  { key: 'length', label: 'At least 8 characters', test: pw => pw.length >= 8 },
  { key: 'upper', label: 'At least one uppercase letter (A–Z)', test: pw => /[A-Z]/.test(pw) },
  { key: 'lower', label: 'At least one lowercase letter (a–z)', test: pw => /[a-z]/.test(pw) },
  { key: 'digit', label: 'At least one number (0–9)', test: pw => /[0-9]/.test(pw) },
  { key: 'special', label: 'At least one special character (!@#$...)', test: pw => /[^A-Za-z0-9\s]/.test(pw) },
]

export function passwordScore(pw = '') {
  if (!pw) return { score: 0, label: 'Enter password', tone: 'empty' }
  const passed = PASSWORD_RULES.filter(r => r.test(pw)).length
  if (passed <= 2) return { score: 1, label: 'Weak', tone: 'weak' }
  if (passed === 3) return { score: 2, label: 'Fair', tone: 'fair' }
  if (passed === 4) return { score: 3, label: 'Good', tone: 'good' }
  return { score: 4, label: 'Strong', tone: 'strong' }
}

export function isStrongPassword(pw = '') {
  return Boolean(pw.trim()) && PASSWORD_RULES.every(r => r.test(pw))
}
