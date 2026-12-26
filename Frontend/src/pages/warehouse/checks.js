import { stockStatus } from '../../utils/format'

export const checks = {
  inventory: {
    label: 'Stock at or below reorder level',
    action: 'Review replenishment quantities',
    matches: row => stockStatus(row) !== 'In stock',
  },
  facilities: {
    label: 'Warehouses at 90% capacity or above',
    action: 'Check available space before accepting more requests',
    matches: row => row.used >= row.capacity * 0.9,
  },
  requests: {
    label: 'Company requests awaiting review',
    action: 'Review the latest company requests',
    matches: row => row.status === 'Submitted',
  },
}
