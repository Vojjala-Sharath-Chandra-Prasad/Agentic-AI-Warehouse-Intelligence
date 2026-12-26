import { useEffect, useRef } from 'react'
import { X } from 'lucide-react'

export default function Dialog({ title, close, children }) {
  const ref = useRef(null)
  useEffect(() => {
    const element = ref.current
    element.showModal()
    return () => element.close()
  }, [])
  return (
    <dialog ref={ref} className="wi-dialog" aria-labelledby="dialog-title" onCancel={close}>
      <header><h2 id="dialog-title">{title}</h2>
        <button aria-label="Close" type="button" onClick={close}><X size={20} /></button>
      </header>
      {children}
    </dialog>
  )
}
