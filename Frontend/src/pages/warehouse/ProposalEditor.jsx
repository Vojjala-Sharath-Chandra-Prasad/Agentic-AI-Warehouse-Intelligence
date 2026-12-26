import { useState } from 'react'
import { useWorkspace } from '../../context/workspace'
import { warehouseApi } from '../../services/warehouse'
import { units } from '../../utils/format'

export default function ProposalEditor({ row }) {
  const { data, commit } = useWorkspace()
  const [selected, setSelected] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState(!row.proposal)
  const draft = row.proposal
  const cities = Object.keys(data.centres)
  const reference = location => cities.find(c => location.toLowerCase().includes(c.toLowerCase())) || ''
  const choices = <><option value="" disabled>Select city</option>{cities.map(c => <option key={c}>{c}</option>)}</>

  async function save(values) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await commit(values ? warehouseApi.analyze(row.id, values) : warehouseApi.publish(row.id, draft.analysis.revision),
        values ? 'Private draft ready for review' : 'Proposal published to the Company')
      setEditing(false)
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Could not confirm this action. Refresh the request and retry.')
    } finally {
      setBusy(false)
    }
  }

  function analyze(event) {
    event.preventDefault()
    if (!selected.length) return setError('Select at least one warehouse.')
    const form = new FormData(event.currentTarget)
    const terms = form.get('terms').trim()
    if (!terms) return setError('Enter proposal terms.')
    save({
      origin: form.get('origin'), distance_weight: Number(form.get('weight')), terms,
      candidates: selected.map(id => ({
        facility_id: id, city: form.get('city-' + id), freight_km: Number(form.get('freight-' + id)),
      })),
    })
  }
  return <section className="co-draft">
    <h2>Location proposal</h2>
    {draft && (!editing || draft.published) ? <>
      <p><b>{draft.status === 'Draft' ? 'Private draft' : draft.status}</b> · From {draft.analysis.origin}</p>
      <p>Proximity {draft.analysis.distance_weight}% · Freight access {100 - draft.analysis.distance_weight}%</p>
      {draft.analysis.sites.map((p, i) => <div className="co-site" key={i}>
        <b>{i ? 'Alternative' : 'Recommended'} · {p.name} · {p.score}/100</b>
        <p>{p.city} · {p.distance_km} km straight-line · {p.freight_km} km to freight road</p>
        <p>Proximity {p.proximity}/100 · Access {p.access}/100</p>
      </div>)}
      <p>{draft.analysis.excluded} excluded for capacity.</p>
      <p className="my-3">{draft.terms}</p>
      {draft.published ? <p>Published {draft.published} IST</p> : <>
        <p>Publishing shares these sites and terms with the Company and locks this proposal.</p>
        <div className="inline-actions">
          <button disabled={busy} onClick={() => setEditing(true)}>Revise sites</button>
          <button disabled={busy} onClick={() => save(null)}>Publish proposal</button>
        </div>
      </>}
    </> : <form className="editor" onSubmit={analyze}>
      <label>Demand centre<select name="origin" required defaultValue={draft?.analysis.origin || reference(row.city)}>{choices}</select></label>
      <label>Proximity weight (%)<input type="number" required min="0" max="100" name="weight" defaultValue={draft?.analysis.distance_weight ?? 60} /></label>
      <p>The remaining weight goes to freight access. Choose up to 20 sites meeting storage and transport needs. Confirm city centres and estimate distance to a major freight road.</p>
      {data.facilities.map(f => <div className="co-site" key={f.id}>
        <label><input type="checkbox" checked={selected.includes(f.id)} disabled={selected.length >= 20 && !selected.includes(f.id)}
          onChange={e => setSelected(e.target.checked ? [...selected, f.id] : selected.filter(id => id !== f.id))} />
          {f.name} · {units(Number((f.capacity - f.used).toFixed(2)))} free</label>
        {selected.includes(f.id) && <>
          <label>Reference city<select required defaultValue={reference(f.city)} name={'city-' + f.id}>{choices}</select></label>
          <label>Freight road distance (km)<input required type="number" min="0" max="5000" step="0.01" name={'freight-' + f.id} /></label>
        </>}
      </div>)}
      <label>Proposal terms<textarea name="terms" rows="3" defaultValue={draft?.terms} required maxLength={500} /></label>
      <button className="primary" disabled={busy}>{busy ? 'Scoring sites…' : 'Analyze sites'}</button>
      {draft && <button type="button" disabled={busy} onClick={() => setEditing(false)}>Keep existing draft</button>}
    </form>}
    {error && <p className="auth-error" role="alert">{error}</p>}
  </section>
}
