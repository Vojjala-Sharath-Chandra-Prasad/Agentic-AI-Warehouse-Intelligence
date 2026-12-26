import { lazy, Suspense } from 'react'
import { Link } from 'react-router-dom'
import { Box, ArrowUpRight, Truck, IndianRupee, Clock3, CircleCheck } from 'lucide-react'
import { useWorkspace } from '../../context/workspace'
import { money } from '../../utils/format'
import Records from '../tables/Records'

const ActivityChart = lazy(() => import('../charts/ActivityChart'))
function metrics({ products, orders }) {
  return [
    ['Catalog items', products.length, Box, 'catalog'],
    ['Awaiting response', orders.filter(r => r.status === 'Pending').length, Clock3, 'incoming'],
    ['In transit', orders.filter(r => r.status === 'Dispatched').length, Truck, 'deliveries'],
    ['Delivered value', money(orders.filter(r => r.status === 'Delivered').reduce((total, row) => total + row.quantity * row.price, 0)), IndianRupee, 'transactions'],
  ]
}

export default function Overview() {
  const { data, activity, href } = useWorkspace()
  return (
    <>
      <div className="metrics">
        {metrics(data).map(([title, value, Icon, page]) => (
          <Link to={href(page)} className="surface metric" key={title}>
            <span className="metric-icon"><Icon size={20} /></span>
            <ArrowUpRight size={16} /><div>{title}</div><strong>{value}</strong>
          </Link>
        ))}
      </div>
      <div className="overview-grid">
        <Suspense fallback={<div className="surface empty">Loading chart…</div>}><ActivityChart /></Suspense>
        <section className="surface recent">
          <div className="surface-head"><h2>Recent activity</h2></div>
          {activity.slice(0, 4).map(({ label, detail, page }, i) => (
            <Link key={i} to={href(page)}><CircleCheck size={17} /><div><b>{label}</b><small>{detail}</small></div></Link>
          ))}
        </section>
      </div>
      <Records compact type="orders" rows={data.orders.slice(0, 5)}
        title="Recent purchase requests"
        tools={<Link className="text-action" to={href('orders')}>View all →</Link>} />
    </>
  )
}
