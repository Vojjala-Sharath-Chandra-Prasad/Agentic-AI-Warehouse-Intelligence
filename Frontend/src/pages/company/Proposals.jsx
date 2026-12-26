import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { FileText, MapPinned } from 'lucide-react'
import { companyApi } from '../../services/company'
import { useWorkspace } from '../../context/workspace'
import { units } from '../../utils/format'
import { Badge } from '../../components/tables/Records'
import Dialog from '../../components/common/Dialog'

export default function Proposals() {
  const { href, data, commit } = useWorkspace()
  const [decision, setDecision] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const { hash } = useLocation()
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [hash])
  async function respond() {
    if (busy) return
    setBusy(true)
    try {
      await commit(companyApi.respond(decision.row.id, decision.status), 'Proposal ' + decision.status.toLowerCase() + '.')
      setDecision(null)
    } catch (err) {
      setError(err.response?.data?.detail || 'Decision unconfirmed. Refresh to check your proposal.')
    } finally {
      setBusy(false)
    }
  }
  if (!data.proposals.length) return <section className="surface empty">
    <FileText /><h2>No published proposals yet</h2>
    <p>When a provider publishes an offer, you can review its sites and terms here.</p>
    <Link className="primary" to={href('my-warehouses') + '?tab=requests'}>Track requests</Link>
  </section>
  return <>
    {data.proposals.map(row => {
      const site = row.analysis.sites[0]
      return <section id={'offer-' + row.id} className="surface padded co-offer" key={row.id}>
        <div className="surface-head"><h2>{site.name}</h2><Badge value={row.status} /></div>
        <b>Request #{row.request} · {row.provider}</b>
        <p className="muted">{site.city} · {units(row.capacity)} · {site.score}/100 · Published {row.published} IST</p>
        <p>{row.terms}</p>
        <div className="co-footer"><Link className="text-action" to={href('planning') + '?proposal=' + row.id}><MapPinned size={16} /> Compare locations</Link>
          {row.status === 'For review' && <div className="inline-actions">{['Accepted','Declined'].map(status =>
            <button key={status} onClick={() => { setError(''); setDecision({ row, status }) }}>
              {status === 'Accepted' ? 'Accept proposal' : 'Decline proposal'}
            </button>)}</div>}
          {row.status === 'Accepted' && <Link className="primary" to={href('my-warehouses') + '?tab=assigned'}>View assignment</Link>}
        </div>
      </section>
    })}
    {decision && <Dialog title="Confirm your decision" close={() => setDecision(null)}>
      <p>{decision.status === 'Accepted' ? 'Reserve ' + units(decision.row.capacity) + ' at ' + decision.row.analysis.sites[0].name + '?' : 'Decline the offer for request #' + decision.row.request + '?'}</p>
      <p className="muted">This decision is final.</p>
      {error && <p role="alert" className="auth-error">{error}</p>}
      <button disabled={busy} className="primary" onClick={respond}>{busy ? 'Saving…' : 'Confirm decision'}</button>
    </Dialog>}
  </>
}
