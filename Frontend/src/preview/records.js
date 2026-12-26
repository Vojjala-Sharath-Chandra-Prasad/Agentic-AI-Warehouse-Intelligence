// Synthetic business inputs, local to one authenticated preview. No forecasts or AI outputs.
const facilities = [
  ['Hyderabad', 2400, 1960], ['Bengaluru', 1800, 1420], ['Chennai', 3200, 2240],
  ['Pune', 2100, 1880], ['Kochi', 1250, 720],
].map(([city, capacity, used], index) => ({
  id: 'WH-00' + (index + 1), name: 'Transviora ' + city + ' Hub', city, capacity, used,
}))

// Public illustration only. Never fetch private operational totals before sign-in.
const capacity = facilities.reduce((sum, site) => sum + site.capacity, 0)
const used = facilities.reduce((sum, site) => sum + site.used, 0)
export const samplePerformance = {
  warehouses: facilities.length, capacity, utilization: Math.round(100 * used / capacity),
}

const suppliers = [
  ['Nexvanta Industrial', 'Hyderabad', 'Packaging'], ['Medviora Healthcare', 'Chennai', 'Healthcare'],
  ['Veltrion Technologies', 'Pune', 'Electronics'], ['Orvanta Supplies', 'Kochi', 'Office supplies'],
].map(([name, city, category], i) => ({ id: 'SUP-000' + (i + 1), name, city, category, status: 'Active' }))

const products = [
  ['Corrugated cartons', 45, 1600], ['Stretch wrap', 320, 780], ['Pallet covers', 110, 325],
  ['Packing tape', 65, 1150], ['Shipping labels', 240, 580], ['Edge protectors', 36, 840],
].map(([name, price, available], i) => ({ id: 'SKU-IND-00' + (i + 1), name, price, available }))

const orders = [
  [0, 480, 'Pending', 0], [1, 120, 'Pending', 1], [2, 185, 'Accepted', 2],
  [3, 350, 'Dispatched', 3], [5, 240, 'Delivered', 4], [4, 90, 'Packing', 0],
  [3, 160, 'Delivered', 2], [0, 320, 'Delivered', 1],
].map(([product, quantity, status, wh], i) => ({
  id: 'PO-000' + (8 - i), product: products[product].name, price: products[product].price,
  supplier: suppliers[0].name, destination: facilities[wh].city, quantity, status, date: '2026-12-' + (16 - i).toString().padStart(2, '0'),
}))

export function previewRecords(role) {
  if (role === 'supplier') return { products, orders }
  throw new Error('No preview data for this role')
}

// Daily counts from a fixed December demo period. Deliberately separate from live activity.
export const movement = {
  supplier: ['Fulfillment volume', 'Units packed', 'Units sent', [87,142,108,132,180,146,211,196,247,205,281,252,312,352], [62,88,92,110,132,101,168,140,207,162,243,200,286,304]],
}
