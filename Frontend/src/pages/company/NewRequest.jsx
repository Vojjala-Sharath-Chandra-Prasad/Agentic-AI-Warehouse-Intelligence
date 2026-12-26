import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Boxes, MapPinned, Truck, Send } from 'lucide-react'
import PlaceAutocompleteInput from '../../components/map/PlaceAutocompleteInput'
import { useWorkspace } from '../../context/workspace'
import { companyApi } from '../../services/company'
import { SEARCH_RADII_KM } from '../../services/maps'
import { companyAnalysisPath } from '../../routes/portals'

export default function NewRequest() {
  const { data, commit, href } = useWorkspace()
  const navigate = useNavigate()
  const [search] = useSearchParams()
  const [service, setService] = useState(
    search.get('type') === 'planning' ? 'AI location planning' : 'Warehouse establishment'
  )
  const [cityText, setCityText] = useState(search.get('city') || '')
  const [geoMeta, setGeoMeta] = useState({
    state: '',
    postal_code: '',
    country: 'India',
    latitude: null,
    longitude: null,
    google_place_id: '',
  })
  const [radiusKm, setRadiusKm] = useState(25)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const values = Object.fromEntries(new FormData(event.currentTarget))
    for (const key of Object.keys(values)) values[key] = String(values[key] ?? '').trim()
    if (!values.city || !values.product_category || !values.notes || !values.transport) {
      setError('Complete the location, category, business and transportation fields.')
      return
    }
    values.expected_units = Number(values.expected_units)
    values.preferred_budget_inr = values.preferred_budget_inr ? Number(values.preferred_budget_inr) : null
    values.preferred_radius_km = Number(radiusKm)
    values.instructions ||= null
    if (geoMeta.latitude != null && geoMeta.longitude != null) {
      values.latitude = Number(geoMeta.latitude)
      values.longitude = Number(geoMeta.longitude)
    }
    if (geoMeta.state) values.state = geoMeta.state
    if (geoMeta.postal_code) values.postal_code = geoMeta.postal_code
    if (geoMeta.country) values.country = geoMeta.country
    if (geoMeta.google_place_id) values.google_place_id = geoMeta.google_place_id

    setBusy(true)
    setError('')
    try {
      await commit(companyApi.submit(values), 'Request sent. Track the provider’s decision in My Warehouses.')
      navigate(service === 'AI location planning' ? companyAnalysisPath : href('my-warehouses') + '?tab=requests')
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not confirm submission. Check My Warehouses before retrying.')
      setBusy(false)
    }
  }

  if (!data.providers.length) return <section className="surface empty" role="status">
    <MapPinned /><h2>No warehouse providers are available yet.</h2><p>Refresh after a provider registers.</p>
  </section>

  return <form className="co-form surface" onSubmit={submit} aria-busy={busy}>
    <fieldset disabled={busy}>
      <legend><MapPinned /> Location and provider</legend>
      <label className="wide">Warehouse provider<select required name="provider_id" defaultValue={
        data.providers.some(p => String(p.id) === search.get('provider'))
          ? search.get('provider')
          : data.providers.length === 1 ? data.providers[0].id : ''
      }>
        <option value="" disabled>Select a service provider</option>
        {data.providers.map(p => <option key={p.id} value={p.id}>{p.name} · #{p.id}</option>)}
      </select></label>
      <label>Service<select name="service" value={service} onChange={e => setService(e.target.value)}>
        <option>Warehouse establishment</option><option>AI location planning</option>
      </select></label>
      <label>Preferred location or region
        <PlaceAutocompleteInput
          name="city"
          required
          value={cityText}
          onChangeText={val => {
            setCityText(val)
            if (!val) setGeoMeta({ state: '', postal_code: '', country: 'India', latitude: null, longitude: null, google_place_id: '' })
          }}
          onPlaceSelect={p => {
            if (!p) return
            const label = p.city || p.name || p.formatted_address || cityText
            setCityText(label.slice(0, 100))
            setGeoMeta({
              state: p.state || '',
              postal_code: p.postal_code || '',
              country: p.country || 'India',
              latitude: p.latitude ?? null,
              longitude: p.longitude ?? null,
              google_place_id: p.place_id || '',
            })
          }}
          placeholder="Search city, district or logistics park…"
        />
      </label>
      <label>Preferred search radius
        <select name="preferred_radius_km" value={radiusKm} onChange={e => setRadiusKm(Number(e.target.value))}>
          {SEARCH_RADII_KM.map(km => <option key={km} value={km}>Within {km} km</option>)}
        </select>
      </label>
    </fieldset>
    <fieldset disabled={busy}>
      <legend><Boxes /> Storage and inventory</legend>
      <label>Required storage capacity (m²)<input name="capacity" type="number" required min="0.01" max="9999999999.99" step="0.01" placeholder="e.g. 850" /></label>
      <label>Storage type<select name="storage"><option>Ambient</option><option>Cold storage</option><option>Industrial</option></select></label>
      <label>Product category<input name="product_category" required maxLength={120} placeholder="e.g. Electronics" /></label>
      <label>Expected inventory volume (units)<input name="expected_units" type="number" required min="1" max="1000000000" step="1" placeholder="e.g. 12000" /></label>
      <label className="wide">Preferred budget (INR ₹) (optional)<input name="preferred_budget_inr" type="number" min="1" max="100000000000" step="0.01" placeholder="e.g. 150000000" /></label>
    </fieldset>
    <fieldset disabled={busy}>
      <legend><Truck /> Operational requirements</legend>
      <label>Business requirements<textarea name="notes" rows={3} required maxLength={500} placeholder="Handling, dispatch and operating hours" /></label>
      <label>Transportation requirements<textarea name="transport" rows={3} required maxLength={500} placeholder="Vehicle type, dock access and delivery routes" /></label>
      <label className="wide">Additional instructions (optional)<textarea name="instructions" rows={2} maxLength={500} /></label>
    </fieldset>
    {error && <p className="auth-error" role="alert">{error}</p>}
    <div className="co-footer"><Link className="text-action" to={href('my-warehouses')}>Cancel</Link>
      <button className="primary" disabled={busy}><Send size={16} />{busy ? 'Submitting…' : service === 'AI location planning' ? 'Submit Location Planning Request' : 'Submit request'}</button>
    </div>
  </form>
}
