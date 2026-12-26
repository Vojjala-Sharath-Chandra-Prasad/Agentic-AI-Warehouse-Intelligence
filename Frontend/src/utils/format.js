export const number = value => new Intl.NumberFormat('en-IN').format(value)
export const money = value => '₹' + number(value)
export const units = value => number(value) + ' m²'
export const utilization = row => Math.round(row.used / row.capacity * 100) + '%'
export const stockStatus = row => row.quantity === 0 ? 'Out of stock' : row.quantity <= row.reorder ? 'Low stock' : 'In stock'
export const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())
