// Local UI preview. No Supplier fulfilment endpoints exist in FastAPI.
export const nextStatus = { Accepted: 'Packing', Packing: 'Dispatched', Dispatched: 'Delivered' }

export function reservePreviewStock(products, order) {
  return products.map(product => product.name === order.product
    ? { ...product, available: product.available - order.quantity } : product)
}
