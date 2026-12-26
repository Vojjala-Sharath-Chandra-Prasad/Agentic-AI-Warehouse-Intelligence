import { Component } from 'react'

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, message: '' }
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, message: error?.message || 'Unexpected rendering error.' }
  }

  render() {
    if (this.state.hasError) {
      return (
        <main style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 24, background: '#f4f8fb' }}>
          <section className="surface" style={{ maxWidth: 480, padding: 24, textAlign: 'center' }} role="alert">
            <h1 style={{ fontSize: 20, fontWeight: 800, marginBottom: 8 }}>Something went wrong</h1>
            <p style={{ color: '#475569', fontSize: 13, marginBottom: 16 }}>{this.state.message}</p>
            <button
              type="button"
              className="m8-btn primary"
              onClick={() => {
                this.setState({ hasError: false, message: '' })
                window.location.assign('/')
              }}
            >
              Reload Workspace
            </button>
          </section>
        </main>
      )
    }
    return this.props.children
  }
}
