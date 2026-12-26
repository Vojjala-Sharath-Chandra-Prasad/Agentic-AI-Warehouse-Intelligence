import { useState } from 'react'
import { ChevronDown, LogOut } from 'lucide-react'
import { useAuth } from '../../context/auth'
import Brand from '../common/Brand'

export default function DashboardHeader() {
  const { user, logout } = useAuth()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)

  async function handleLogout() {
    setBusy(true)
    setError(false)
    try {
      await logout()
    } catch {
      setError(true)
      setBusy(false)
    }
  }

  return (
    <header className="bg-[#083d40] text-white">
      <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-5 p-5 sm:px-8">
        <Brand />
        <div className="flex items-center justify-between gap-4 w-full sm:w-auto">
          <details className="relative">
            <summary className="flex items-center gap-1 cursor-pointer font-semibold capitalize text-sm">
              {user.role} dashboard <ChevronDown size={16} />
            </summary>
            <div className="absolute z-10 mt-3 w-60 bg-white text-slate-800 rounded-xl p-4 shadow-lg text-sm wrap-anywhere">
              <p className="font-semibold">{user.full_name}</p>
              <p>@{user.username}</p>
              <p>{user.email}</p>
              {user.phone && <p>{user.phone}</p>}
            </div>
          </details>
          <button className="flex items-center gap-2 text-sm border border-white/40 rounded-lg px-3 py-2 hover:bg-white/10"
            onClick={handleLogout} disabled={busy}>
            <LogOut size={16} /> {busy ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      </div>
      {error && <p role="alert" className="p-3 bg-red-50 text-center text-red-700">Sign out failed. Check your connection and try again.</p>}
    </header>
  )
}
