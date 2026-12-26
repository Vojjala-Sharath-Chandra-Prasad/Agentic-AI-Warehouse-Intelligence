import { Boxes, MapPinned, ChartNoAxesCombined, Sparkles, ShieldCheck } from 'lucide-react'
import { useAuth } from '../context/auth'
import Brand from '../components/common/Brand'
import { samplePerformance } from '../preview/records'
import { number } from '../utils/format'
import warehouse from '../assets/warehouse-night.png'
import '../components/auth/auth.css'

function Showcase() {
  return <aside className="auth-brand" aria-label="Warehouse Intelligence platform">
    <Brand />
    <div className="auth-pitch">
      <h2>Intelligent Warehouses.<br /><span>Smarter Businesses.</span></h2>
      <div className="auth-features">
        <div><MapPinned /><b>AI Location Planning</b><span>Compare potential sites</span></div>
        <div><Boxes /><b>Inventory Intelligence</b><span>Spot low stock early</span></div>
        <div><ChartNoAxesCombined /><b>Operational Excellence</b><span>Track orders and deliveries</span></div>
      </div>
    </div>
    <div className="auth-art">
      <img src={warehouse} width="1774" height="887" fetchPriority="high"
        alt="Distribution centre with illuminated loading bays and delivery trucks" />
      <div className="art-callout">
        <span className="art-callout-icon" aria-hidden="true"><Sparkles size={18} /></span>
        <div><b>AI recommendations</b><span>Compare sites by distance and freight access.</span></div>
      </div>
    </div>
    <section className="auth-stats" aria-label="Sample warehouse performance">
      <h3>Sample warehouse performance</h3>
      <dl>
        <div><dt>Warehouses</dt><dd>{samplePerformance.warehouses}</dd></div>
        <div><dt>Storage capacity</dt><dd>{number(samplePerformance.capacity)} <small>m²</small></dd></div>
        <div><dt>Space used</dt><dd>{samplePerformance.utilization}%</dd></div>
      </dl>
    </section>
  </aside>
}

export default function AuthLayout({ title, subtitle, children }) {
  const { unavailable } = useAuth()
  return (
    <main className="auth-shell">
      <Showcase />
      <section className="auth-panel" aria-labelledby="auth-title">
        <div className="auth-form">
          <Brand />
          <h1 id="auth-title">{title}</h1>
          <p className="auth-subtitle">{subtitle}</p>
          {unavailable && <p className="auth-error mb-4" role="alert">
            Account service unavailable. <button type="button" className="underline" onClick={() => window.location.reload()}>Retry connection</button>
          </p>}
          {children}
          <div className="auth-security"><ShieldCheck size={16} /> Sign out when you finish on a shared device.</div>
        </div>
      </section>
    </main>
  )
}
