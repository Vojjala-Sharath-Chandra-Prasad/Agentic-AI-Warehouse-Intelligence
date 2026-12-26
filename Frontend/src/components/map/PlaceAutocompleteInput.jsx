import { useEffect, useId, useRef, useState } from 'react'
import { MapPin, X } from 'lucide-react'
import { hasFrontendMapsKey, loadMapsLibraries } from '../../services/googleMapsLoader'
import { mapsApi } from '../../services/maps'
import './warehouse-map.css'

function extractAddressParts(components = []) {
  const out = { city: '', state: '', postal_code: '', country: 'India' }
  components.forEach(comp => {
    const types = comp.types || []
    const text = comp.longText || comp.long_name || comp.shortText || ''
    if (!text) return
    if (!out.city && (types.includes('locality') || types.includes('administrative_area_level_2'))) {
      out.city = text
    }
    if (!out.state && types.includes('administrative_area_level_1')) {
      out.state = text
    }
    if (!out.postal_code && types.includes('postal_code')) {
      out.postal_code = text
    }
    if (types.includes('country')) {
      out.country = text
    }
  })
  return out
}

export default function PlaceAutocompleteInput({
  id,
  'aria-label': ariaLabel,
  name = 'address',
  value = '',
  onChangeText,
  onPlaceSelect,
  placeholder = 'Search city, industrial area, or address via Google Places…',
  disabled = false,
  required = false,
  allowBackendFallback = true,
  className = '',
  ariaInvalid,
  ariaDescribedBy,
}) {
  const listId = useId()
  const [suggestions, setSuggestions] = useState([])
  const [open, setOpen] = useState(false)
  const [activeIdx, setActiveIdx] = useState(-1)
  const [hint, setHint] = useState('')
  const sessionTokenRef = useRef(null)
  const placesLibRef = useRef(null)
  const debounceRef = useRef(null)
  const [typedValue, setTypedValue] = useState(null)

  useEffect(() => {
    const q = String(value || '').trim()
    if (value !== typedValue || q.length < 3 || disabled) {
      return
    }

    let cancelled = false
    window.clearTimeout(debounceRef.current)
    debounceRef.current = window.setTimeout(async () => {
      try {
        if (hasFrontendMapsKey()) {
          if (!placesLibRef.current) {
            const loaded = await loadMapsLibraries(['places'])
            placesLibRef.current = loaded.places
          }
          const places = placesLibRef.current
          if (places?.AutocompleteSuggestion) {
            if (!sessionTokenRef.current && places.AutocompleteSessionToken) {
              sessionTokenRef.current = new places.AutocompleteSessionToken()
            }
            const req = {
              input: q,
              includedRegionCodes: ['in'],
            }
            if (sessionTokenRef.current) {
              req.sessionToken = sessionTokenRef.current
            }
            const resp = await places.AutocompleteSuggestion.fetchAutocompleteSuggestions(req)
            if (cancelled) return
            const list = (resp?.suggestions || [])
              .map(item => item.placePrediction)
              .filter(Boolean)
              .slice(0, 6)
              .map(pred => ({
                kind: 'js',
                place_id: pred.placeId,
                primary: pred.mainText?.text || pred.text?.text || '',
                secondary: pred.secondaryText?.text || '',
                prediction: pred,
              }))
            setSuggestions(list)
            setOpen(list.length > 0)
            setHint('')
            return
          }
        }

        if (allowBackendFallback) {
          const data = await mapsApi.searchPlaces({ query: q, max_results: 5 })
          if (cancelled) return
          const list = (data?.places || []).map(p => ({
            kind: 'api',
            place_id: p.place_id,
            primary: p.name || p.address,
            secondary: p.address || [p.city, p.state].filter(Boolean).join(', '),
            raw: p,
          }))
          setSuggestions(list)
          setOpen(list.length > 0)
          setHint('')
        }
      } catch {
        if (cancelled) return
        setSuggestions([])
        setOpen(false)
        setHint('Manual address entry enabled (Google Places autocomplete unavailable).')
      }
    }, 300)

    return () => {
      cancelled = true
      window.clearTimeout(debounceRef.current)
    }
  }, [value, typedValue, disabled, allowBackendFallback])

  async function selectOption(option) {
    setTypedValue(null)
    setOpen(false)
    setSuggestions([])
    setActiveIdx(-1)

    if (option.kind === 'api' && option.raw) {
      const p = option.raw
      const formatted = p.address || option.primary
      onChangeText?.(formatted)
      onPlaceSelect?.({
        formatted_address: formatted,
        name: p.name || option.primary,
        place_id: p.place_id || null,
        latitude: p.latitude ?? null,
        longitude: p.longitude ?? null,
        city: p.city || '',
        state: p.state || '',
        postal_code: p.postal_code || '',
        country: p.country || 'India',
      })
      return
    }

    try {
      const place = option.prediction?.toPlace?.()
      if (place?.fetchFields) {
        await place.fetchFields({
          fields: ['id', 'displayName', 'formattedAddress', 'location', 'addressComponents'],
        })
        // End billing session cleanly and rotate token for next search
        if (placesLibRef.current?.AutocompleteSessionToken) {
          sessionTokenRef.current = new placesLibRef.current.AutocompleteSessionToken()
        } else {
          sessionTokenRef.current = null
        }
        const parts = extractAddressParts(place.addressComponents || [])
        const formatted = place.formattedAddress || `${option.primary}, ${option.secondary}`
        const lat = typeof place.location?.lat === 'function' ? place.location.lat() : place.location?.lat
        const lng = typeof place.location?.lng === 'function' ? place.location.lng() : place.location?.lng
        onChangeText?.(formatted)
        onPlaceSelect?.({
          formatted_address: formatted,
          name: place.displayName || option.primary,
          place_id: place.id || option.place_id || null,
          latitude: lat != null ? Number(lat) : null,
          longitude: lng != null ? Number(lng) : null,
          ...parts,
        })
        return
      }
    } catch {
      // Fallback to text description if Place Details fetch fails
    }

    const fallbackText = [option.primary, option.secondary].filter(Boolean).join(', ')
    onChangeText?.(fallbackText)
    onPlaceSelect?.({
      formatted_address: fallbackText,
      name: option.primary,
      place_id: option.place_id || null,
      latitude: null,
      longitude: null,
      city: '',
      state: '',
      postal_code: '',
      country: 'India',
    })
  }

  function handleKeyDown(e) {
    if (!open || !suggestions.length) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActiveIdx(i => (i + 1) % suggestions.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActiveIdx(i => (i <= 0 ? suggestions.length - 1 : i - 1))
    } else if (e.key === 'Enter' && activeIdx >= 0) {
      e.preventDefault()
      void selectOption(suggestions[activeIdx])
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div className="pa-input-wrap">
      <div className="pa-field-row">
        <input
          id={id}
          name={name}
          type="text"
          role="combobox"
          aria-label={ariaLabel}
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-invalid={ariaInvalid}
          aria-describedby={ariaDescribedBy}
          className={className}
          value={value}
          disabled={disabled}
          required={required}
          placeholder={placeholder}
          autoComplete="off"
          onChange={e => {
            const next = e.target.value
            setTypedValue(next)
            setActiveIdx(-1)
            if (next.trim().length < 3) {
              setSuggestions([])
              setOpen(false)
            }
            onChangeText?.(next)
          }}
          onKeyDown={handleKeyDown}
          onBlur={() => {
            setTypedValue(null)
            window.setTimeout(() => setOpen(false), 180)
          }}
        />
        {value && !disabled && (
          <button
            type="button"
            className="pa-clear-btn"
            aria-label="Clear address"
            onClick={() => {
              setTypedValue(null)
              onChangeText?.('')
              onPlaceSelect?.(null)
              setSuggestions([])
              setOpen(false)
            }}
          >
            <X size={14} aria-hidden="true" />
          </button>
        )}
      </div>

      {open && suggestions.length > 0 && (
        <ul id={listId} role="listbox" className="pa-dropdown">
          {suggestions.map((opt, idx) => (
            <li key={opt.place_id || idx} role="option" aria-selected={idx === activeIdx}>
              <button
                type="button"
                className={`pa-option ${idx === activeIdx ? 'active' : ''}`}
                onMouseDown={e => e.preventDefault()}
                onClick={() => void selectOption(opt)}
              >
                <strong><MapPin size={12} style={{ display: 'inline', marginRight: 5 }} />{opt.primary}</strong>
                {opt.secondary && <span>{opt.secondary}</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
      {hint && <span className="pa-hint">{hint}</span>}
    </div>
  )
}
