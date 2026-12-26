import { useEffect, useRef, useState } from 'react'
import { AuthContext } from './auth'
import { getSession, register as registerUser, signIn, signOut } from '../services/auth'

export default function AuthProvider({ children }) {
  const [session, setSession] = useState(null)
  const [status, setStatus] = useState('loading')
  const [signedIn, setSignedIn] = useState(false)
  const [welcomeMessage, setWelcomeMessage] = useState('')
  const channel = useRef(null)
  const pending = useRef(null)
  const signingIn = useRef(false)

  useEffect(() => {
    async function restore() {
      if (signingIn.current) return
      pending.current?.abort()
      const controller = new AbortController()
      pending.current = controller
      try {
        const profile = await getSession(controller.signal)
        if (controller.signal.aborted) return
        setSession(profile)
        setStatus('ready')
      } catch (error) {
        if (controller.signal.aborted) return
        setSession(null)
        setStatus(error.response?.status === 401 ? 'ready' : 'unavailable')
      }
    }

    restore()
    channel.current = new BroadcastChannel('warehouse-auth')
    channel.current.onmessage = restore
    const onExpired = () => {
      setSession(null)
      setStatus('ready')
    }
    window.addEventListener('auth:expired', onExpired)
    window.addEventListener('focus', restore)
    window.addEventListener('pageshow', restore)
    return () => {
      pending.current?.abort()
      channel.current.close()
      window.removeEventListener('auth:expired', onExpired)
      window.removeEventListener('focus', restore)
      window.removeEventListener('pageshow', restore)
    }
  }, [])

  async function registerAccount(fields) {
    pending.current?.abort()
    signingIn.current = true
    try {
      const profile = await registerUser(fields)
      setSession(profile)
      setSignedIn(true)
      setWelcomeMessage('Account created successfully. Welcome to Warehouse Intelligence!')
      setStatus('ready')
      channel.current.postMessage('changed')
      return profile
    } finally {
      signingIn.current = false
    }
  }

  async function login(credentials, role) {
    pending.current?.abort()
    signingIn.current = true
    try {
      const profile = await signIn(credentials, role)
      setSession(profile)
      setSignedIn(true)
      setWelcomeMessage('')
      setStatus('ready')
      channel.current.postMessage('changed')
    } finally {
      signingIn.current = false
    }
  }

  async function logout() {
    await signOut()
    setSignedIn(false)
    setWelcomeMessage('')
    pending.current?.abort()
    setSession(null)
    channel.current.postMessage('changed')
  }

  if (status === 'loading') {
    return (
      <main className="grid min-h-screen place-content-center bg-slate-50 text-slate-700 text-center p-6">
        <p role="status">Checking your session…</p>
      </main>
    )
  }

  return (
    <AuthContext.Provider value={{
      user: session?.user,
      login,
      registerAccount,
      logout,
      signedIn,
      welcomeMessage,
      unavailable: status === 'unavailable',
    }}>
      {children}
    </AuthContext.Provider>
  )
}
