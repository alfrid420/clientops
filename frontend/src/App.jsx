import { useEffect, useState } from 'react'
import { api, getUser, login, logout } from './api'
import Landing from './Landing'
import WorkspaceView from './WorkspaceView'

const DEMO_PASSWORD = 'demo1234'

export default function App() {
  const [user, setUser] = useState(() => getUser())
  const [view, setView] = useState('landing') // landing | login | dashboard | workspace
  const [workspaceId, setWorkspaceId] = useState(null)
  const [workspaces, setWorkspaces] = useState([])
  const [loading, setLoading] = useState(false)
  const [launching, setLaunching] = useState(false)
  const [quickLoginEmail, setQuickLoginEmail] = useState(null)
  const [error, setError] = useState('')
  const [loginForm, setLoginForm] = useState({ email: '', password: '' })

  async function loadWorkspaces() {
    try {
      setWorkspaces(await api('/api/workspaces'))
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => {
    if (user && view === 'dashboard') loadWorkspaces()
  }, [user, view])

  async function doLogin(email, password) {
    const u = await login(email, password)
    setUser(u)
    return u
  }

  async function handleLaunchDemo() {
    setLaunching(true)
    setError('')
    try {
      await doLogin('implementer@clientops.demo', DEMO_PASSWORD)
      const list = await api('/api/workspaces')
      setWorkspaces(list)
      const nw = list.find((w) => w.company === 'Northwind Traders') || list[0]
      if (nw) {
        setWorkspaceId(nw.id)
        setView('workspace')
      } else {
        setView('dashboard')
      }
    } catch (e) {
      setError(`Demo sign-in failed: ${e.message}. The API may be waking up (free tier sleeps when idle) — try again in a minute.`)
      setView('login')
    } finally {
      setLaunching(false)
    }
  }

  async function handleQuickLogin(email) {
    setQuickLoginEmail(email)
    setError('')
    try {
      await doLogin(email, DEMO_PASSWORD)
      setView('dashboard')
    } catch (e) {
      setError(`Sign-in failed: ${e.message}`)
    } finally {
      setQuickLoginEmail(null)
    }
  }

  function handleLogout() {
    logout()
    setUser(null)
    setView('landing')
    setWorkspaceId(null)
  }

  return (
    <div>
      <header className="topbar">
        <div className="topbar-inner">
          <a className="logo" href="#" onClick={(e) => { e.preventDefault(); setView('landing'); setWorkspaceId(null) }}>
            <span className="logo-mark">◈</span> ClientOps
          </a>
          <nav>
            <button onClick={() => { setView('landing'); setWorkspaceId(null) }}>Home</button>
            {user && <button onClick={() => setView('dashboard')}>Workspaces</button>}
          </nav>
          <div className="spacer" />
          {user ? (
            <>
              <span className="user-chip">Signed in as <b>{user.name}</b> ({user.role})</span>
              <button className="btn btn-ghost btn-small" onClick={handleLogout}>Sign out</button>
            </>
          ) : (
            <button className="btn btn-ghost btn-small" onClick={() => setView('login')}>Sign in</button>
          )}
        </div>
      </header>

      {view === 'landing' && (
        <Landing
          onLaunchDemo={handleLaunchDemo}
          launching={launching}
          onQuickLogin={handleQuickLogin}
          quickLoginEmail={quickLoginEmail}
        />
      )}

      {view === 'login' && (
        <div className="page wrap" style={{ maxWidth: 460 }}>
          <h1>Sign in</h1>
          <p className="sub">Demo accounts — password <b>demo1234</b> for all of them.</p>
          {error && <div className="error">{error}</div>}
          <form className="card" onSubmit={async (e) => {
            e.preventDefault()
            setLoading(true); setError('')
            try {
              await doLogin(loginForm.email, loginForm.password)
              setView('dashboard')
            } catch (err) { setError(err.message) } finally { setLoading(false) }
          }}>
            <div className="form-grid" style={{ gridTemplateColumns: '1fr' }}>
              <div><label>Email</label><input type="email" required value={loginForm.email} onChange={(e) => setLoginForm({ ...loginForm, email: e.target.value })} placeholder="implementer@clientops.demo" /></div>
              <div><label>Password</label><input type="password" required value={loginForm.password} onChange={(e) => setLoginForm({ ...loginForm, password: e.target.value })} placeholder="demo1234" /></div>
            </div>
            <button className="btn" type="submit" disabled={loading} style={{ marginTop: 14, width: '100%' }}>
              {loading ? (<><span className="spinner" />Signing in…</>) : 'Sign in'}
            </button>
          </form>
          <div className="card" style={{ marginTop: 14 }}>
            <h3>Demo logins</h3>
            <p><code>implementer@clientops.demo</code> — staff, all workspaces</p>
            <p><code>customer@clientops.demo</code> — Northwind Traders (customer view)</p>
            <p><code>admin@clientops.demo</code> — full access</p>
            <p style={{ color: 'var(--muted)', fontSize: '0.88rem' }}>Password for all: <b>demo1234</b></p>
          </div>
        </div>
      )}

      {view === 'dashboard' && user && (
        <div className="page wrap">
          <h1>Workspaces</h1>
          <p className="sub">
            {user.role === 'customer'
              ? 'Your workspace — you only ever see your own account.'
              : 'Every customer onboarding workspace. Pick one to open its health view, plan, config, incidents and handover.'}
          </p>
          {error && <div className="error">{error}</div>}
          <div className="cards">
            {workspaces.map((w) => (
              <div className="card" key={w.id}>
                <h3>{w.company}</h3>
                <p>{w.industry || '—'} · {w.plan} plan · Owner: {w.owner || 'unassigned'}</p>
                <p className="meta">Contact: {w.contact_name} · Target go-live: {w.target_go_live || 'not set'}</p>
                <p className="meta"><span className="badge badge-violet">{w.status.replace('_', ' ')}</span> {w.is_demo && <span className="badge badge-grey">demo data</span>}</p>
                <button className="btn btn-small" style={{ marginTop: 10 }} onClick={() => { setWorkspaceId(w.id); setView('workspace') }}>
                  Open workspace →
                </button>
              </div>
            ))}
          </div>
          {workspaces.length === 0 && <p>No workspaces yet.</p>}
          {user.role !== 'customer' && (
            <div className="card" style={{ marginTop: 16 }}>
              <h3>What to try</h3>
              <p>Open <b>Northwind Traders</b>: complete the “Configuration &amp; SSO setup” milestone with evidence, check the masked secrets in Config, open the resolved P1 incident to read its timeline and runbook, then generate the handover summary.</p>
              <p>Then sign out and sign in as <b>customer@clientops.demo</b> — the same workspace, but no internal notes, no audit log, no handover tab.</p>
            </div>
          )}
        </div>
      )}

      {view === 'workspace' && user && workspaceId && (
        <WorkspaceView workspaceId={workspaceId} user={user} onBack={() => setView('dashboard')} />
      )}

      <footer className="footer">
        <div className="wrap">
          ClientOps — customer implementation + support portal. Part of the OpsBridge ecosystem.
          Demo data is fictional and labelled. Secrets are masked everywhere. Ecosystem status is a live check, not a hardcoded value.
        </div>
      </footer>
    </div>
  )
}
