import { useWorkspace } from '../../context/workspace'

import { nextStatus, reservePreviewStock } from '../../preview/supplier'

export default function OrderActions({ row, page }) {
  const { data, save, update } = useWorkspace()
  function respond(status) {
    if (status === 'Accepted') {
      update('products', reservePreviewStock(data.products, row))
    }
    save('orders', { ...row, status }, status === 'Dispatched' ? 'deliveries' : 'orders')
  }
  if (row.status === 'Pending') {
    const product = data.products.find(p => p.name === row.product)
    return <div className="inline-actions">
      {product && product.available >= row.quantity
        ? <button onClick={() => respond('Accepted')}>Accept</button> : <span>Insufficient stock</span>}
      <button onClick={() => respond('Rejected')}>Reject</button>
    </div>
  }
  if (page !== 'transactions' && nextStatus[row.status]) {
    return <button className="text-action" onClick={() => respond(nextStatus[row.status])}>Mark {nextStatus[row.status].toLowerCase()}</button>
  }
  return '—'
}
