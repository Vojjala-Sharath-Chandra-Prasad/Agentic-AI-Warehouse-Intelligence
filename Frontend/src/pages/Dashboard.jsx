import { useCallback, useEffect, useState } from 'react'
import {
  Database,
  Server,
  Monitor,
  Globe,
  Activity,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
} from 'lucide-react'

import { getSystemHealth } from '../services/api'

function Dashboard() {
  const [health, setHealth] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const checkHealth = useCallback(async () => {
    setLoading(true)
    setError('')
    setHealth(null)

    try {
      const data = await getSystemHealth()
      setHealth(data)
    } catch (err) {
      setHealth(err.response?.data || null)

      setError(
        err.response?.status === 503
          ? 'Backend available, but MySQL is disconnected.'
          : 'Unable to connect to the backend.'
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timer = setTimeout(checkHealth, 0)
    return () => clearTimeout(timer)
  }, [checkHealth])

  const services = [
    {
      name: 'React Frontend',
      technology: 'React.js + Vite',
      connected: true,
      icon: Monitor,
    },
    {
      name: 'FastAPI Backend',
      technology: 'Python 3.12',
      connected: health?.backend === 'FastAPI',
      icon: Server,
    },
    {
      name: 'MySQL Database',
      technology: 'MySQL 8.4.9',
      connected: health?.database_status === 'connected',
      icon: Database,
    },
  ]

  const configuration = [
    {
      label: 'Environment',
      value: health?.environment,
    },
    {
      label: 'Faker Locale',
      value: health?.faker_locale,
    },
    {
      label: 'Data Region',
      value: health?.faker_region,
    },
    {
      label: 'Currency',
      value: health?.currency,
    },
    {
      label: 'H3 Resolution',
      value: health?.h3_resolution,
    },
    {
      label: 'Application Version',
      value: health?.version,
    },
  ]

  const systemReady =
    !loading &&
    !error &&
    health?.status === 'healthy' &&
    services.every((service) => service.connected)

  return (
    <section className="system-status">
      <button
            onClick={checkHealth}
            disabled={loading}
            className="flex items-center gap-2 bg-teal-700
                       text-white px-4 py-2 rounded-lg
                       hover:bg-teal-800 disabled:opacity-50"
          >
            <RefreshCw
              size={16}
              className={loading ? 'animate-spin' : ''}
            />

            Refresh Status
      </button>

        {/* Loading Status */}

        {loading && (
          <div className="bg-blue-100 text-blue-800
                          p-4 rounded-lg mb-6">
            Checking system connectivity...
          </div>
        )}

        {/* Error Status */}

        {error && (
          <div className="bg-red-100 text-red-800
                          p-4 rounded-lg mb-6
                          flex items-center gap-3">

            <AlertCircle size={22} />

            {error}

          </div>
        )}

        {/* Successful Connectivity */}

        {systemReady && (
          <div className="bg-emerald-100 text-emerald-800
                          p-4 rounded-lg mb-6
                          flex items-center gap-3">

            <CheckCircle2 size={22} />

            All core systems are operational.

          </div>
        )}

        {/* Service Connectivity Cards */}

        <div className="grid grid-cols-1
                        md:grid-cols-3 gap-6">

          {services.map((service) => {
            const Icon = service.icon

            return (
              <div
                key={service.name}
                className="bg-white border border-slate-200
                           rounded-xl p-6 shadow-sm"
              >

                <div className="bg-teal-50 w-fit
                                p-3 rounded-lg mb-4">

                  <Icon
                    size={30}
                    className="text-teal-700"
                  />

                </div>

                <h3 className="font-semibold text-lg">
                  {service.name}
                </h3>

                <p className="text-slate-500 text-sm mt-1">
                  {service.technology}
                </p>

                <span
                  className={`inline-block mt-4 px-3 py-1
                    rounded-full text-sm font-medium ${service.connected
                      ? 'bg-green-100 text-green-700'
                      : loading
                        ? 'bg-slate-100 text-slate-600'
                        : 'bg-red-100 text-red-700'
                    }`}
                >
                  {service.connected
                    ? 'Connected'
                    : loading
                      ? 'Checking'
                      : 'Disconnected'}
                </span>

              </div>
            )
          })}

        </div>

        {/* Project Configuration */}

        <section className="bg-white border border-slate-200
                            rounded-xl p-6 mt-8 shadow-sm">

          <div className="flex items-center gap-3 mb-6">

            <Globe className="text-teal-700" />

            <h3 className="text-lg font-semibold">
              Project Configuration
            </h3>

          </div>

          <div className="grid grid-cols-2
                          md:grid-cols-3 gap-6">

            {configuration.map((item) => (
              <div
                key={item.label}
                className="bg-slate-50 p-4 rounded-lg"
              >

                <p className="text-sm text-slate-500">
                  {item.label}
                </p>

                <p className="font-semibold mt-1">
                  {item.value ?? 'Unavailable'}
                </p>

              </div>
            ))}

          </div>

        </section>

        {/* Overall System Status */}

        <section className="bg-white border border-slate-200
                            rounded-xl p-6 mt-6 shadow-sm">

          <div className="flex items-center gap-3">

            <Activity className="text-teal-700" />

            <h3 className="text-lg font-semibold">
              Overall System Status
            </h3>

          </div>

          <p className={`mt-4 text-xl font-bold ${systemReady
              ? 'text-green-600'
              : loading
                ? 'text-teal-700'
                : 'text-red-600'
            }`}>

            {systemReady
              ? 'SYSTEM OPERATIONAL'
              : loading
                ? 'CHECKING SYSTEM'
                : 'SYSTEM REQUIRES ATTENTION'}

          </p>

        </section>

    </section>
  )
}

export default Dashboard
