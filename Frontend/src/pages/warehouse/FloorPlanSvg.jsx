import { useMemo, useState } from 'react'
import { LocateFixed, Move, Search, ZoomIn, ZoomOut } from 'lucide-react'

const CELL = 40

function rackColorState({ binsOnRack, recommendedBinIds, highFreqBinIds }) {
  if (!binsOnRack.length) return { fill: '#e2e8f0', stroke: '#64748b', label: 'Blocked / Empty' }
  if (binsOnRack.every(b => b.status === 'Blocked' || b.status === 'Maintenance')) {
    return { fill: '#e2e8f0', stroke: '#475569', label: 'Blocked' }
  }
  if (binsOnRack.some(b => recommendedBinIds.has(b.id))) {
    return { fill: '#fef3c7', stroke: '#d97706', label: 'Optimization Recommended' }
  }
  if (binsOnRack.some(b => highFreqBinIds.has(b.id))) {
    return { fill: '#ede9fe', stroke: '#7c3aed', label: 'High-Frequency Storage' }
  }
  if (binsOnRack.every(b => b.status === 'Full' || b.volume_utilization_pct >= 95)) {
    return { fill: '#fee2e2', stroke: '#dc2626', label: 'Full Capacity' }
  }
  if (binsOnRack.some(b => b.occupied_quantity > 0)) {
    return { fill: '#dbeafe', stroke: '#2563eb', label: 'Partially Occupied' }
  }
  return { fill: '#dcfce7', stroke: '#16a34a', label: 'Available' }
}

export default function FloorPlanSvg({
  layoutView,
  bins,
  recommendations = [],
  binRoutes = {},
  selectedRackId,
  selectedBinId,
  onSelectRack,
  onSelectBin,
}) {
  const layout = layoutView?.layout
  const zones = layoutView?.zones || []
  const aisles = layoutView?.aisles || []
  const racks = layoutView?.racks || []
  const shelves = layoutView?.shelves || []

  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [dragging, setDragging] = useState(null)
  const [search, setSearch] = useState('')
  const [occFilter, setOccFilter] = useState('')
  const [catFilter, setCatFilter] = useState('')

  const recommendedBinIds = useMemo(
    () => new Set(recommendations.filter(r => r.status === 'Pending' && r.recommended_bin_id).map(r => r.recommended_bin_id)),
    [recommendations]
  )
  const highFreqBinIds = useMemo(() => {
    const aProdIds = new Set(recommendations.filter(r => r.abc_class === 'A').map(r => r.product_id))
    const ids = new Set()
    bins.forEach(b => {
      if ((b.assignments || []).some(a => aProdIds.has(a.product_id))) ids.add(b.id)
    })
    return ids
  }, [bins, recommendations])

  const categories = useMemo(() => {
    const s = new Set()
    bins.forEach(b => (b.assignments || []).forEach(a => a.category && s.add(a.category)))
    return Array.from(s)
  }, [bins])

  const binsByRack = useMemo(() => {
    const map = {}
    bins.forEach(b => {
      map[b.rack_id] = map[b.rack_id] || []
      map[b.rack_id].push(b)
    })
    return map
  }, [bins])

  const filteredBinIds = useMemo(() => {
    const q = search.trim().toLowerCase()
    return new Set(
      bins
        .filter(b => {
          if (occFilter === 'Available' && (b.status !== 'Available' || b.occupied_quantity > 0)) return false
          if (occFilter === 'Occupied' && b.occupied_quantity <= 0) return false
          if (occFilter === 'Full' && b.status !== 'Full') return false
          if (occFilter === 'Blocked' && !['Blocked', 'Maintenance'].includes(b.status)) return false
          if (catFilter && !(b.assignments || []).some(a => a.category === catFilter)) return false
          if (q) {
            const matchLoc = b.location_code.toLowerCase().includes(q)
            const matchProd = (b.assignments || []).some(
              a => a.product_name.toLowerCase().includes(q) || a.sku.toLowerCase().includes(q)
            )
            return matchLoc || matchProd
          }
          return true
        })
        .map(b => b.id)
    )
  }, [bins, search, occFilter, catFilter])

  if (!layout) {
    return (
      <div className="m9-floor-card">
        <p style={{ color: 'var(--muted)', fontSize: 13 }}>
          No floor layout configured yet. Load the synthetic multi-zone sample or create a floor layout to render the 2D warehouse floor plan.
        </p>
      </div>
    )
  }

  const width = layout.grid_cols * CELL
  const height = layout.grid_rows * CELL

  const selectedRack = racks.find(r => r.id === selectedRackId) || racks[0] || null
  const rackShelves = selectedRack ? shelves.filter(s => s.rack_id === selectedRack.id) : []
  const selectedBin = bins.find(b => b.id === selectedBinId) || null
  const activeRoute = selectedBin && binRoutes[selectedBin.id]?.reachable ? binRoutes[selectedBin.id] : null

  return (
    <div className="m9-floor-split">
      <section className="m9-floor-card" aria-label="Interactive 2D Warehouse Floor Plan">
        <div className="m9-floor-toolbar">
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, flex: '1 1 320px' }}>
            <div className="m8-search" style={{ minHeight: 34, flex: '1 1 160px' }}>
              <Search size={14} />
              <input
                aria-label="Floor plan product or bin search"
                placeholder="Search SKU or bin…"
                value={search}
                onChange={e => setSearch(e.target.value)}
              />
            </div>
            <select className="m8-select" aria-label="Occupancy filter" value={occFilter} onChange={e => setOccFilter(e.target.value)} style={{ minHeight: 34 }}>
              <option value="">All Occupancy</option>
              <option value="Available">Available</option>
              <option value="Occupied">Partially Occupied</option>
              <option value="Full">Full Capacity</option>
              <option value="Blocked">Blocked / Maint</option>
            </select>
            <select className="m8-select" aria-label="Product category filter" value={catFilter} onChange={e => setCatFilter(e.target.value)} style={{ minHeight: 34 }}>
              <option value="">All Categories</option>
              {categories.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div className="m8-actions">
            <button type="button" className="m8-btn" aria-label="Zoom out floor plan" onClick={() => setZoom(z => Math.max(0.6, Number((z - 0.15).toFixed(2))))}><ZoomOut size={14} /></button>
            <button type="button" className="m8-btn" aria-label="Zoom in floor plan" onClick={() => setZoom(z => Math.min(2.2, Number((z + 0.15).toFixed(2))))}><ZoomIn size={14} /></button>
            <button type="button" className="m8-btn" aria-label="Reset floor plan view" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }) }}><LocateFixed size={14} /> Reset</button>
          </div>
        </div>

        <div
          className="m9-svg-viewport"
          onPointerDown={e => setDragging({ x: e.clientX - pan.x, y: e.clientY - pan.y })}
          onPointerMove={e => { if (dragging) setPan({ x: e.clientX - dragging.x, y: e.clientY - dragging.y }) }}
          onPointerUp={() => setDragging(null)}
          onPointerLeave={() => setDragging(null)}
        >
          <svg
            width="100%"
            height="100%"
            viewBox={`0 0 ${width} ${height}`}
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
              transformOrigin: 'center center',
            }}
            role="img"
            aria-label={`Warehouse floor plan ${layout.length_m}m by ${layout.width_m}m`}
          >
            {/* Grid Lines */}
            <rect x={0} y={0} width={width} height={height} fill="#f8fbfd" stroke="#94a3b8" strokeWidth={2} />
            {Array.from({ length: layout.grid_cols + 1 }, (_, i) => (
              <line key={`v-${i}`} x1={i * CELL} y1={0} x2={i * CELL} y2={height} stroke="#e2e8f0" strokeWidth={0.7} />
            ))}
            {Array.from({ length: layout.grid_rows + 1 }, (_, j) => (
              <line key={`h-${j}`} x1={0} y1={j * CELL} x2={width} y2={j * CELL} stroke="#e2e8f0" strokeWidth={0.7} />
            ))}

            {/* Storage Zones */}
            {zones.map(z => (
              <g key={z.id}>
                <rect
                  x={z.x_start * CELL}
                  y={z.y_start * CELL}
                  width={(z.x_end - z.x_start + 1) * CELL}
                  height={(z.y_end - z.y_start + 1) * CELL}
                  fill={z.color_hex || '#10b981'}
                  fillOpacity={0.09}
                  stroke={z.color_hex || '#10b981'}
                  strokeWidth={1.5}
                  strokeDasharray="5 3"
                />
                <text x={z.x_start * CELL + 6} y={z.y_start * CELL + 15} fontSize={11} fontWeight={700} fill="#1e293b">
                  Zone {z.code} ({z.zone_type})
                </text>
              </g>
            ))}

            {/* Walkable Aisles */}
            {aisles.map(a => (
              <rect
                key={a.id}
                x={a.x_start * CELL}
                y={a.y_start * CELL}
                width={(a.x_end - a.x_start + 1) * CELL}
                height={(a.y_end - a.y_start + 1) * CELL}
                fill="#ecfeff"
                fillOpacity={0.85}
                stroke="#a5f3fc"
                strokeWidth={1}
              />
            ))}

            {/* Blocked Cells / Obstacles */}
            {(layout.blocked_cells || []).map(([bx, by], idx) => (
              <g key={`blk-${idx}`}>
                <rect x={bx * CELL + 2} y={by * CELL + 2} width={CELL - 4} height={CELL - 4} rx={4} fill="#cbd5e1" stroke="#475569" strokeWidth={1.2} />
                <text x={bx * CELL + CELL / 2} y={by * CELL + CELL / 2 + 4} textAnchor="middle" fontSize={9} fontWeight={700} fill="#334155">BLK</text>
              </g>
            ))}

            {/* Receiving Dock & Dispatch Bay */}
            <g>
              <rect x={layout.receiving_x * CELL + 2} y={layout.receiving_y * CELL + 2} width={CELL - 4} height={CELL - 4} rx={6} fill="#0ea5e9" />
              <text x={layout.receiving_x * CELL + CELL / 2} y={layout.receiving_y * CELL + CELL / 2 + 4} textAnchor="middle" fontSize={10} fontWeight={800} fill="white">RCV</text>
            </g>
            <g>
              <rect x={layout.dispatch_x * CELL + 2} y={layout.dispatch_y * CELL + 2} width={CELL - 4} height={CELL - 4} rx={6} fill="#007450" />
              <text x={layout.dispatch_x * CELL + CELL / 2} y={layout.dispatch_y * CELL + CELL / 2 + 4} textAnchor="middle" fontSize={10} fontWeight={800} fill="white">DSP</text>
            </g>

            {/* Walkable Picking Route Overlay */}
            {activeRoute && activeRoute.path?.length > 1 && (
              <polyline
                fill="none"
                stroke="#f59e0b"
                strokeWidth={3.5}
                strokeDasharray="6 4"
                points={activeRoute.path.map(([px, py]) => `${px * CELL + CELL / 2},${py * CELL + CELL / 2}`).join(' ')}
              />
            )}

            {/* Racks (click selects Rack & shows shelf levels) */}
            {racks.map(r => {
              const rBins = binsByRack[r.id] || []
              const match = rBins.some(b => filteredBinIds.has(b.id))
              const style = rackColorState({ binsOnRack: rBins, recommendedBinIds, highFreqBinIds })
              const isSel = selectedRack?.id === r.id
              return (
                <g
                  key={r.id}
                  style={{ cursor: 'pointer', opacity: match || (!search && !occFilter && !catFilter) ? 1 : 0.25 }}
                  onClick={e => {
                    e.stopPropagation()
                    onSelectRack(r)
                    if (rBins.length) onSelectBin(rBins[0])
                  }}
                >
                  <rect
                    x={r.x_coord * CELL + 3}
                    y={r.y_coord * CELL + 3}
                    width={CELL - 6}
                    height={CELL - 6}
                    rx={6}
                    fill={style.fill}
                    stroke={isSel ? '#0c2137' : style.stroke}
                    strokeWidth={isSel ? 2.5 : 1.5}
                  />
                  <text
                    x={r.x_coord * CELL + CELL / 2}
                    y={r.y_coord * CELL + CELL / 2 + 4}
                    textAnchor="middle"
                    fontSize={10}
                    fontWeight={800}
                    fill="#0f172a"
                  >
                    {r.code}
                  </text>
                </g>
              )
            })}
          </svg>
        </div>

        <div className="m9-legend" aria-label="Floor plan legend">
          <span className="m9-legend-item"><span className="m9-swatch" style={{ background: '#dcfce7' }} /> Available</span>
          <span className="m9-legend-item"><span className="m9-swatch" style={{ background: '#dbeafe' }} /> Partially Occupied</span>
          <span className="m9-legend-item"><span className="m9-swatch" style={{ background: '#fee2e2' }} /> Full</span>
          <span className="m9-legend-item"><span className="m9-swatch" style={{ background: '#fef3c7' }} /> Optimization Recommended</span>
          <span className="m9-legend-item"><span className="m9-swatch" style={{ background: '#ede9fe' }} /> High-Freq (Class A)</span>
          <span className="m9-legend-item"><span className="m9-swatch" style={{ background: '#e2e8f0' }} /> Blocked / Unavailable</span>
          <span className="m9-legend-item"><Move size={12} color="#d97706" /> Shortest Walkable Picking Route</span>
        </div>
      </section>

      <aside className="m9-floor-card" aria-label="Rack and Shelf Detail Panel">
        <div>
          <h3 style={{ fontSize: 15, fontWeight: 800 }}>
            {selectedRack ? `Rack ${selectedRack.code} · Shelf Levels` : 'Select a Rack on Floor Plan'}
          </h3>
          {selectedRack && (
            <p style={{ fontSize: 12, color: 'var(--muted)', margin: '2px 0 0' }}>
              Grid ({selectedRack.x_coord}, {selectedRack.y_coord}) · Type: {selectedRack.allowed_storage_type} · Max {selectedRack.max_weight_kg} kg
            </p>
          )}
        </div>

        {rackShelves.map(shelf => {
          const shelfBins = bins.filter(b => b.shelf_id === shelf.id)
          return (
            <div key={shelf.id} className="m9-shelf-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, fontWeight: 700 }}>
                <span>Shelf {shelf.code} (Level {shelf.level_number})</span>
                <span style={{ color: 'var(--muted)' }}>Max {shelf.max_weight_kg} kg</span>
              </div>
              {shelfBins.map(bin => {
                const badgeCls =
                  bin.status === 'Blocked' || bin.status === 'Maintenance' ? 'grey'
                    : bin.status === 'Full' ? 'red'
                      : bin.occupied_quantity > 0 ? 'cyan'
                        : 'green'
                return (
                  <button
                    key={bin.id}
                    type="button"
                    className={`m9-bin-chip ${selectedBin?.id === bin.id ? 'selected' : ''}`}
                    onClick={() => onSelectBin(bin)}
                  >
                    <div>
                      <strong>{bin.location_code}</strong>
                      <div style={{ fontSize: 11, color: 'var(--muted)' }}>
                        Vol {bin.volume_utilization_pct}% · Wt {bin.occupied_weight_kg}/{bin.max_weight_kg} kg
                      </div>
                    </div>
                    <span className={`m8-pill ${badgeCls}`}>{bin.status}</span>
                  </button>
                )
              })}
            </div>
          )
        })}

        {selectedBin && (
          <div className="surface" style={{ padding: 12, fontSize: 12, display: 'grid', gap: 6 }}>
            <h4 style={{ fontSize: 13, fontWeight: 800 }}>Bin Inspection: {selectedBin.location_code}</h4>
            <div><strong>Dimensions:</strong> {selectedBin.length_cm} × {selectedBin.width_cm} × {selectedBin.height_cm} cm</div>
            <div><strong>Storage Type:</strong> {selectedBin.storage_type}</div>
            <div><strong>Picking Route from Dispatch:</strong> {activeRoute ? `${activeRoute.distance_m} m (walkable Dijkstra)` : 'Select bin after running optimization'}</div>
            <div>
              <strong>Assigned Products ({selectedBin.assignments?.length || 0}):</strong>
              {(selectedBin.assignments || []).length ? (
                <ul style={{ margin: '4px 0 0', paddingLeft: 16 }}>
                  {selectedBin.assignments.map(a => (
                    <li key={a.id}>{a.product_name} ({a.sku}): <strong>{a.assigned_quantity}</strong> units</li>
                  ))}
                </ul>
              ) : (
                <span style={{ color: 'var(--muted)' }}> Empty bin</span>
              )}
            </div>
          </div>
        )}
      </aside>
    </div>
  )
}
