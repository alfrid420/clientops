import { useEffect, useState } from 'react'
import { api } from './api'

const STORY = [
  { n: 1, title: 'Create a workspace', text: 'A new customer — Northwind Traders — gets an onboarding workspace with contacts, target dates and an owner.' },
  { n: 2, title: 'Kickoff & plan', text: 'Milestones with acceptance criteria, dependencies and due dates. Nothing completes without evidence.' },
  { n: 3, title: 'Configure the integration', text: 'Endpoints and keys go in the configuration register. Secrets are encrypted and masked — never shown, even to admins.' },
  { n: 4, title: 'Readiness checklist', text: 'Checklists track the go-live gate. A milestone stays blocked until its dependency is done.' },
  { n: 5, title: 'Log a P1 incident', text: 'Invoice sync stops. It auto-escalates to Incident Response with a 30-minute response SLA — and a runbook.' },
  { n: 6, title: 'Resolve & hand over', text: 'Follow the timeline to resolution, then generate the go-live + support handover summary in one click.' },
]

const DEMO_ROLES = [
  { role: 'Implementer', email: 'implementer@clientops.demo', desc: 'Staff view — all workspaces, technical notes, plans and config.' },
  { role: 'Customer', email: 'customer@clientops.demo', desc: 'Northwind Traders — sees only their own workspace, in plain language.' },
  { role: 'Admin', email: 'admin@clientops.demo', desc: 'Full access — workspaces, handover, audit log.' },
]

export default function Landing({ onLaunchDemo, launching, onQuickLogin, quickLoginEmail }) {
  const [eco, setEco] = useState(null)
  const [ecoError, setEcoError] = useState(false)

  useEffect(() => {
    let cancelled = false
    api('/api/ecosystem/status', { auth: false })
      .then((d) => { if (!cancelled) setEco(d) })
      .catch(() => { if (!cancelled) setEcoError(true) })
    return () => { cancelled = true }
  }, [])

  return (
    <div>
      <section className="hero">
        <div className="wrap">
          <h1>Every customer, from kickoff<br />to go-live — in one workspace.</h1>
          <p className="lede">
            ClientOps is the customer implementation and support portal for B2B software teams.
            Onboarding, configuration, incidents, knowledge base and the support handover —
            with strict access control so customers only ever see their own account.
          </p>
          <div className="hero-cta">
            <button className="btn" onClick={onLaunchDemo} disabled={launching}>
              {launching ? (<><span className="spinner" />Opening demo…</>) : '▶ Launch live demo'}
            </button>
            <a className="btn btn-outline" href="#story">See the demo story ↓</a>
          </div>
          <p className="hero-note">No sign-up, no setup. Demo logins use password <b>demo1234</b>. All demo data is fictional and clearly labelled.</p>
        </div>
      </section>

      <section className="section" id="story">
        <div className="wrap">
          <h2>The demo story — kickoff to handover in 2 minutes</h2>
          <p className="sub">Open the demo and follow Northwind Traders through the whole journey. Every step below is real, working functionality — not screenshots.</p>
          <div className="story">
            {STORY.map((s) => (
              <div className="story-step" key={s.n}>
                <div className="n">{s.n}</div>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <h2>Try it as each role</h2>
          <p className="sub">The same workspace looks different depending on who you are. Customers see plain language and only their own data; staff see technical notes, all tenants and the audit log.</p>
          <div className="role-grid">
            {DEMO_ROLES.map((r) => (
              <div className="card role-card" key={r.email}>
                <h3>{r.role}</h3>
                <p>{r.desc}</p>
                <p className="meta"><code>{r.email}</code></p>
                <button
                  className="btn btn-ghost btn-small"
                  style={{ marginTop: 10 }}
                  disabled={quickLoginEmail === r.email}
                  onClick={() => onQuickLogin(r.email)}
                >
                  {quickLoginEmail === r.email ? (<><span className="spinner" />Signing in…</>) : `Sign in as ${r.role}`}
                </button>
              </div>
            ))}
          </div>
          <div className="demo-banner" style={{ marginTop: 16 }}>
            <b>Demo data:</b> Northwind Traders, Acme Retail and Globex Logistics are fictional companies.
            Secrets in the configuration register are demo placeholders, encrypted at rest and masked in every view.
          </div>
        </div>
      </section>

      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <h2>What it does</h2>
          <div className="cards">
            <div className="card"><h3>Onboarding workspaces</h3><p>One workspace per customer — contacts, target go-live date, owner and status from kickoff to live.</p></div>
            <div className="card"><h3>Implementation plans</h3><p>Milestones with acceptance criteria, dependencies, due dates, checklists and completion evidence. Dependencies are enforced, not suggested.</p></div>
            <div className="card"><h3>Configuration register</h3><p>Endpoints and settings per customer. Secrets are Fernet-encrypted and only ever shown masked — even to admins.</p></div>
            <div className="card"><h3>Incidents &amp; escalation</h3><p>Severity, impact, workaround and resolution. P1/P2 auto-escalate to the right team with a response SLA; customers see plain-language updates, staff see the technical notes.</p></div>
            <div className="card"><h3>Knowledge base</h3><p>Searchable troubleshooting articles and runbooks — including the invoice-sync runbook linked to the resolved P1.</p></div>
            <div className="card"><h3>Customer health &amp; handover</h3><p>Progress, open critical issues, overdue tasks and recent activity in one view — then a one-click go-live + support handover summary.</p></div>
          </div>
        </div>
      </section>

      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <h2>Live ecosystem status</h2>
          <p className="sub">Real HTTP checks from this server against the other four projects — not hardcoded green lights. A service shown as unreachable could not be reached at check time.</p>
          {ecoError && <p className="error">Could not reach the ClientOps API to run the live check. The API may be waking up (free tier sleeps when idle) — try again in a minute.</p>}
          {!eco && !ecoError && <p className="loading"><span className="spinner" />Checking the live services…</p>}
          {eco && (
            <div className="eco-row">
              {eco.services.map((s) => (
                <div className="eco-chip" key={s.name}>
                  <span className={`dot ${s.ok ? 'dot-ok' : 'dot-bad'}`} />
                  <span><b>{s.name}</b> — {s.ok ? `${s.status_code} · ${s.latency_ms} ms` : 'unreachable'}</span>
                </div>
              ))}
              <div className="eco-chip"><span>{eco.healthy}/{eco.total} healthy · checked {new Date(eco.checked_at).toLocaleTimeString()}</span></div>
            </div>
          )}
        </div>
      </section>

      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <div className="honesty">
            <h3>What&rsquo;s real / what&rsquo;s demo</h3>
            <ul>
              <li><b>Real:</b> workspaces, plans, config register (encrypted + masked secrets), incidents with escalation routing, KB search, communication log, health scoring, handover generation, RBAC and tenant isolation — all enforced server-side and covered by automated tests.</li>
              <li><b>Real:</b> the ecosystem status above — genuine HTTP checks against the live OpsBridge, IntegrationHub, QualityGate and ShipOps URLs.</li>
              <li><b>Demo data:</b> the three seeded customers and their history are fictional, created for the demo. Anything a user creates after sign-in is real activity in this database.</li>
              <li><b>Not a live integration:</b> ClientOps does not write to OpsBridge or IntegrationHub. It only reads their public pages for the status check above. No email or Slack notifications are sent — escalations are recorded with their SLA in the app.</li>
            </ul>
          </div>
        </div>
      </section>
    </div>
  )
}
