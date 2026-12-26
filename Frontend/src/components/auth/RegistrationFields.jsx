import { useState } from 'react'
import { MapPin } from 'lucide-react'
import { Field } from './Field'
import GmailInput from './GmailInput'
import PlaceAutocompleteInput from '../map/PlaceAutocompleteInput'

function Organization({ name, contact = 'Contact person' }) {
  return (
    <div className="auth-pair">
      <Field label={name} name="organization_name" autoComplete="organization" minLength={2} maxLength={160} />
      <Field label={contact} name="full_name" autoComplete="name" minLength={2} maxLength={120} />
    </div>
  )
}

function ContactDetails({ address }) {
  const [addressText, setAddressText] = useState('')
  const [geo, setGeo] = useState({
    city: '',
    state: '',
    postal_code: '',
    country: 'India',
    latitude: '',
    longitude: '',
    google_place_id: '',
  })

  return (
    <>
      <div className="auth-pair">
        <GmailInput label="Business email" name="email" autoComplete="email" />
        <Field label="Phone number" name="phone" type="tel" autoComplete="tel" maxLength={24}
          placeholder="+91 98765 43210" />
      </div>
      <div className="auth-field">
        <label htmlFor="reg-address">{address}</label>
        <PlaceAutocompleteInput
          id="reg-address"
          name="address"
          required
          allowBackendFallback={false}
          value={addressText}
          onChangeText={val => {
            setAddressText(val)
            if (!val) {
              setGeo({ city: '', state: '', postal_code: '', country: 'India', latitude: '', longitude: '', google_place_id: '' })
            }
          }}
          onPlaceSelect={place => {
            if (!place) return
            setAddressText(place.formatted_address || addressText)
            setGeo({
              city: place.city || '',
              state: place.state || '',
              postal_code: place.postal_code || '',
              country: place.country || 'India',
              latitude: place.latitude != null ? String(place.latitude) : '',
              longitude: place.longitude != null ? String(place.longitude) : '',
              google_place_id: place.place_id || '',
            })
          }}
          placeholder="Street, city, state and PIN code"
        />
        <input type="hidden" name="city" value={geo.city} />
        <input type="hidden" name="state" value={geo.state} />
        <input type="hidden" name="postal_code" value={geo.postal_code} />
        <input type="hidden" name="country" value={geo.country} />
        <input type="hidden" name="latitude" value={geo.latitude} />
        <input type="hidden" name="longitude" value={geo.longitude} />
        <input type="hidden" name="google_place_id" value={geo.google_place_id} />
        {geo.latitude && geo.longitude && (
          <p className="auth-hint" style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
            <MapPin size={12} aria-hidden="true" /> Coordinates verified ({Number(geo.latitude).toFixed(4)}, {Number(geo.longitude).toFixed(4)})
          </p>
        )}
      </div>
    </>
  )
}

export function WarehouseFields() {
  return (
    <>
      <Organization name="Warehouse name" contact="Owner/administrator name" />
      <ContactDetails address="Warehouse address" />
      <Field label="Warehouse capacity (m²)" name="warehouse_capacity_m2" type="number" inputMode="decimal"
        min="0.01" step="0.01" max="9999999999.99" />
    </>
  )
}

export function CompanyFields() {
  return (
    <>
      <Organization name="Company name" />
      <ContactDetails address="Company address" />
      <Field label="Business type" name="business_type" minLength={2} maxLength={100}
        placeholder="e.g. Manufacturing" />
    </>
  )
}

export function SupplierFields() {
  return (
    <>
      <Organization name="Supplier/business name" />
      <ContactDetails address="Supplier address" />
      <div>
        <Field label="Product categories" name="product_categories" maxLength={1238}
          placeholder="e.g. Packaging, Labels" aria-describedby="categories-help" />
        <p className="auth-hint" id="categories-help">Separate up to 20 categories with commas.</p>
      </div>
    </>
  )
}
