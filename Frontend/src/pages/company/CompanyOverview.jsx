import { lazy, Suspense, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, ArrowRight, ClipboardList, FileCheck2, Warehouse, MapPinned, Sparkles } from 'lucide-react'
import { useWorkspace } from '../../context/workspace'
import { number, units } from '../../utils/format'
import Records from '../../components/tables/Records'
import RecordDialog from '../warehouse/RecordDialog'
import './company.css'

const ActivityChart = lazy(() => import('../../components/charts/ActivityChart'))

export default function CompanyOverview({ report = false }) {
  const { data: { plans, facilities, proposals }, href } = useWorkspace()
  const [review, setReview] = useState(null)
  const pending = proposals.filter(p => p.status === 'For review')
  const latest = pending[0] || proposals[0]
  const best = latest?.analysis.sites[0]
  const cards = [
    ['My Requests', plans.length, ClipboardList, 'my-warehouses?tab=requests', plans.filter(p => p.status === 'Under review').length + ' under review'],
    ['Proposals to Review', pending.length, FileCheck2, 'my-warehouses?tab=proposals', proposals.length + ' published'],
    ['Assigned Warehouses', facilities.length, Warehouse, 'my-warehouses?tab=assigned', units(facilities.reduce((n, f) => n + f.capacity, 0)) + ' reserved'],
    ['Nearby Services', number(facilities.length), MapPinned, 'nearby', 'Discover regional warehouse hubs'],
  ]
  return <>
    <div className="wh-stats">{cards.map(([label, count, Icon, target, sub]) =>
      <Link to={href(target.split('?')[0]) + (target.includes('?') ? '?' + target.split('?')[1] : '')} className="surface wh-stat" key={label}>
        <div><span><Icon size={21} /></span><ArrowUpRight size={17} /></div>
        <h2>{label}</h2><strong>{count}</strong><small>{sub}</small>
      </Link>)}</div>
    <div className="wh-grid">
      <Suspense fallback={<div className="surface empty">Loading request history…</div>}><ActivityChart /></Suspense>
      {report ? <section className="surface padded">
        <h2>Request outcomes</h2>
        {['Submitted', 'Under review', 'Approved', 'Rejected'].map(status => {
          const count = plans.filter(p => p.status === status).length
          return <div className="co-outcome" key={status}><span>{status}</span><b>{count}</b>
            <progress value={count} max={plans.length || 1} /></div>
        })}
      </section> : <section className="co-feature">
        <h2><Sparkles size={19} /> AI Location Planning</h2>
        {best ? <><strong>{best.name}</strong><p>{best.city} · Suitability {best.score}/100 · Request #{latest.request}</p>
          <Link to={href('planning') + '?proposal=' + latest.id}>View comparison <ArrowRight size={16} /></Link></> :
          <><MapPinned size={46} strokeWidth={1.5} /><strong>Explore candidate cities</strong>
          <p>Choose a region on the map. Compare distances and access when your provider publishes a proposal.</p>
          <Link to={href('planning')}>Open the map <ArrowRight size={16} /></Link></>}
      </section>}
    </div>
    <Records type="plans" compact rows={report ? plans : plans.slice(0, 5)}
      title={report ? 'Request history' : 'Recent requests'}
      tools={<Link className="text-action" to={href('my-warehouses') + '?tab=requests'}>View all →</Link>}
      action={row => <button className="text-action" onClick={() => setReview(row)}>Details</button>} />
    {review && <RecordDialog page="requests" row={review} close={() => setReview(null)} />}
  </>
}
