import { useAuth } from '../context/auth'
import { useWorkspace } from '../context/workspace'
import { labels } from '../routes/portals'
import Editor from '../components/forms/Editor'

export default function Profile() {
  const { user } = useAuth()
  const { organization, setOrganization, alerts, setAlerts, setMessage } = useWorkspace()
  return (
    <div className="overview-grid">
      <section className="surface padded">
        <h2>Account details</h2>
        <dl className="profile-fields">
          {Object.entries({ Name: user.full_name, Username: user.username, Email: user.email,
            Phone: user.phone || 'Not provided', Role: labels[user.role],
            Organization: user.organization_name, Address: user.address,
            'Business type': user.business_type,
            Capacity: user.warehouse_capacity_m2 && user.warehouse_capacity_m2 + ' m²',
            Categories: user.product_categories?.join(', '),
          }).filter(([, value]) => value).map(([key, value]) =>
            <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}
        </dl>
      </section>
      <section className="surface padded">
        <h2>Workspace preferences</h2>
        <p className="muted">Display preferences reset on reload.</p>
        <label className="inline-actions"><input type="checkbox" checked={alerts} onChange={() => setAlerts(!alerts)} /> Show notification indicator</label>
        <Editor button="Apply preferences" fields={[{ key: 'organization', label: labels[user.role] + ' display name' }]}
          initial={{ organization }} submit={values => {
            setOrganization(values.organization)
            setMessage('Display name updated')
          }} />
      </section>
    </div>
  )
}
