import { useState } from 'react'
import { ArrowDown, ArrowUp, ArrowUpDown, Search } from 'lucide-react'
import { number } from '../../utils/format'

const columns = {
  area_name: 'Region', population: 'Population', density_per_km2: 'Density / km²',
  score: 'Population score', status: 'Analysis status',
}

export default function PopulationComparison({ rows, selected, choose, peak }) {
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [city, setCity] = useState('')
  const [sort, setSort] = useState('population')
  const [ascending, setAscending] = useState(false)
  const [page, setPage] = useState(0)
  const matches = rows.filter(row => (!status || status === row.status) && (!city || city === row.city) &&
    [row.area_name, row.city, row.site?.region_name].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  matches.sort((a, b) => {
    const left = a[sort], right = b[sort]
    if (left == null || right == null) return Number(left == null) - Number(right == null)
    const delta = typeof left === 'string' ? left.localeCompare(right, 'en-IN') : left - right
    return ascending ? delta : -delta
  })
  function order(field) {
    setPage(0)
    setAscending(field === sort ? !ascending : ['area_name', 'status'].includes(field))
    setSort(field)
  }
  const start = page * 10
  return <section className="surface records pa-comparison" aria-label="Population comparison">
    <div className="surface-head">
      <div><h2>Region comparison</h2><p className="muted">{matches.length} of {rows.length} records · Scores apply to each linked candidate</p></div>
      <div className="filters">
        <label><Search size={16} /><input type="search" aria-label="Search regions or candidates"
          placeholder="Region or candidate" value={query} onChange={e => { setQuery(e.target.value); setPage(0) }} /></label>
        <select aria-label="Filter by city" value={city} onChange={e => { setCity(e.target.value); setPage(0) }}>
          <option value="">All cities</option>
          {[...new Set(rows.map(r => r.city))].sort().map(name => <option key={name}>{name}</option>)}
        </select>
        <select aria-label="Filter by analysis status" value={status} onChange={e => { setStatus(e.target.value); setPage(0) }}>
          <option value="">All statuses</option>
          {[...new Set(rows.map(r => r.status))].sort().map(name => <option key={name}>{name}</option>)}
        </select>
        <div className="pa-mobile-sort">
          <select aria-label="Sort records" value={sort} onChange={e => order(e.target.value)}>
            {Object.entries(columns).map(([key, title]) => <option key={key} value={key}>{title}</option>)}
          </select>
          <button className="text-action" onClick={() => order(sort)}>{ascending ? 'Ascending ↑' : 'Descending ↓'}</button>
        </div>
      </div>
    </div>
    <div className="scroll-table"><table>
      <thead><tr>{Object.entries(columns).map(([key, title]) => {
        const Icon = key !== sort ? ArrowUpDown : ascending ? ArrowUp : ArrowDown
        return <th key={key} aria-sort={key !== sort ? 'none' : ascending ? 'ascending' : 'descending'}>
          <button onClick={() => order(key)}>{title}<Icon size={13} /></button>
        </th>
      })}</tr></thead>
      <tbody>{matches.slice(start, start + 10).map(row =>
        <tr key={row.key} className={row.key === selected?.key ? 'pa-active' : ''}>
          <td data-label="Region"><button className="text-action" aria-pressed={row.key === selected?.key}
            onClick={() => choose(row)}>{row.area_name}<small>{[row.site?.region_name, row.city].filter(Boolean).join(' · ')}</small>
          </button></td>
          <td data-label="Population">{number(row.population)}
            <div className="pa-bar"><i style={{ width: row.population / (peak || 1) * 100 + '%' }} /></div>
          </td>
          <td data-label="Density / km²">{number(row.density_per_km2)}</td>
          <td data-label="Population score">{row.score == null ? 'Unavailable' :
            <div className="pa-score-bar"><meter min="0" max="100" value={row.score} aria-label={row.area_name + ' score'} />
              <b>{row.score}/100</b></div>}</td>
          <td data-label="Analysis status"><span className={'badge ' + (row.score != null ? 'good' : 'info')}>{row.status}</span></td>
        </tr>)}</tbody>
    </table></div>
    {!matches.length && <p className="padded muted">{rows.length ? 'No matching regions. Try another search or filter.' : 'No population records.'}</p>}
    {matches.length > 10 && <div className="surface-head">
      <button className="text-action" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
      {start + 1}–{Math.min(start + 10, matches.length)} of {matches.length}
      <button className="text-action" disabled={start + 10 >= matches.length} onClick={() => setPage(page + 1)}>Next</button>
    </div>}
  </section>
}
