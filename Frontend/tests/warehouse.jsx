import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import '@fontsource-variable/manrope'
import '../src/index.css'
import { AuthContext } from '../src/context/auth'
import AppRoutes from '../src/routes/AppRoutes'

// Isolated render fixture. No login, cookies, API response stubs or production entry point.
if (import.meta.env.MODE === 'test') {
  const user = { id: 0, full_name: 'Component Test', email: 'fixture@avenstra.example', role: 'warehouse' }
  createRoot(document.getElementById('root')).render(
    <MemoryRouter initialEntries={[window.location.search === '?population' ? '/warehouse/location-planning/population' : '/dashboard/warehouse']}>
      <AuthContext.Provider value={{ user }}><AppRoutes /></AuthContext.Provider>
    </MemoryRouter>,
  )
}
