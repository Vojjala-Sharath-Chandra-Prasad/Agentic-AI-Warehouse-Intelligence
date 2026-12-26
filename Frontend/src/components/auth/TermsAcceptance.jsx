import { useState } from 'react'
import Dialog from '../common/Dialog'

export default function TermsAcceptance() {
  const [open, setOpen] = useState(false)
  return <>
    <div className="auth-terms">
      {/* The API accepts only registration fields. This check is local to the form. */}
      <input id="accept-terms" type="checkbox" required aria-labelledby="terms-label terms-title" />
      <div>
        <label id="terms-label" htmlFor="accept-terms">I agree to the </label>
        <button id="terms-title" type="button" onClick={() => setOpen(true)}>Terms of Use</button>
      </div>
    </div>
    {open && <Dialog title="Terms of Use" close={() => setOpen(false)}>
      <p>By creating an account, you agree to use Warehouse Intelligence only for operations you are authorised to perform on behalf of your organisation.</p>
      <ul className="my-4 list-disc space-y-2 pl-5">
        <li>Use accurate business details and your assigned account role.</li>
        <li>Keep sign-in credentials private.</li>
        <li>Review recommendations and verify business details before approving requests or accepting proposals.</li>
      </ul>
      <button type="button" className="auth-submit w-full" onClick={() => setOpen(false)}>Return to registration</button>
    </Dialog>}
  </>
}
