import { useEffect, useState } from 'react'
import { api } from './api'

const PHASE_LABEL = { kickoff: 'Kickoff', configuring: 'Configuring', integration_testing: 'Integration testing', training: 'Training', go_live: 'Go-live', live: 'Live' }
const SEV_BADGE = { P1: 'badge-p1', P2: 'badge-p2', P3: 'badge-p3', P4: 'badge-p4' }
const HEALTH_BADGE = { Green: 'badge-green', Amber: 'badge-amber', Red: 'badge-red' }

function HealthBadge({ health }) {
  return <span className={`badge ${HEALTH_BADGE[health] || 'badge-grey'}`}>{health} health</span>
}

export default function WorkspaceView({ workspaceId, user, onBack }) {
  const isStaff = user.role === 'admin' || user.role === 'implementer'
  const [tab, setTab] = useState('overview')
  const [ws, setWs] = useState(null)
  const [health, setHealth] = useState(null)
  const [milestones, setMilestones] = useState([])
  const [config, setConfig] = useState([])
  const [incidents, setIncidents] = useState([])
  const [comms, setComms] = useState([])
  const [kb, setKb] = useState([])
  const [kbQuery, setKbQuery] = useState('')
  const [selectedIncident, setSelectedIncident] = useState(null)
  const [handover, setHandover] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [showForm, setShowForm] = useState(null) // 'milestone' | 'config' | 'incident' | 'comm'
  const [form, setForm] = useState({})

  async function load() {
    setError('')
    try {
      const [w, h, ms, cfg, inc, cm, kbList] = await Promise.all([
        api(`/api/workspaces/${workspaceId}`),
        api(`/api/workspaces/${workspaceId}/health`),
        api(`/api/workspaces/${workspaceId}/milestones`),
        api(`/api/workspaces/${workspaceId}/config`),
        api(`/api/workspaces/${workspaceId}/incidents`),
        api(`/api/workspaces/${workspaceId}/comms`),
        api('/api/kb'),
      ])
      setWs(w); setHealth(h); setMilestones(ms); setConfig(cfg)
      setIncidents(inc); setComms(cm); setKb(kbList)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [workspaceId])

  async function searchKb(q) {
    setKbQuery(q)
    if (q.trim().length < 2) {
      const list = await api('/api/kb').catch(() => [])
      setKb(list)
      return
    }
    try {
      setKb(await api(`/api/kb/search?q=${encodeURIComponent(q)}`))
    } catch { /* keep previous list */ }
  }

  function flash(msg) {
    setNotice(msg)
    setTimeout(() => setNotice(''), 4000)
  }

  async function submitForm(e) {
    e.preventDefault()
    setError('')
    try {
      if (showForm === 'milestone') {
        await api(`/api/workspaces/${workspaceId}/milestones`, { method: 'POST', body: {
          title: form.title, phase: form.phase || 'implementation',
          due_date: form.due_date || null, description: form.description || null,
          acceptance_criteria: form.acceptance_criteria || null,
        }})
        flash('Milestone added.')
      } else if (showForm === 'config') {
        await api(`/api/workspaces/${workspaceId}/config`, { method: 'POST', body: {
          key: form.key, value: form.value, is_secret: !!form.is_secret,
          category: form.category || 'general', description: form.description || null,
        }})
        flash('Configuration registered. Secrets are stored encrypted and shown masked only.')
      } else if (showForm === 'incident') {
        const inc = await api(`/api/workspaces/${workspaceId}/incidents`, { method: 'POST', body: {
          title: form.title, severity: form.severity || 'P3',
          impact: form.impact || null, affected_service: form.affected_service || null,
          customer_message: form.customer_message || null,
        }})
        flash(inc.escalated_to ? `Incident logged and auto-escalated to ${inc.escalated_to}.` : 'Incident logged.')
      } else if (showForm === 'comm') {
        await api(`/api/workspaces/${workspaceId}/comms`, { method: 'POST', body: {
          kind: form.kind || 'status_update', title: form.title, body: form.body,
          visible_to_customer: form.visible_to_customer !== false,
        }})
        flash('Communication logged.')
      }
      setShowForm(null); setForm({})
      load()
    } catch (err) { setError(err.message) }
  }

  async function completeMilestone(m, evidence) {
    if (!evidence) { setError('Completion evidence is required — write what proves this milestone is done.'); return }
    try {
      await api(`/api/workspaces/${workspaceId}/milestones/${m.id}`, { method: 'PATCH', body: { status: 'completed', evidence } })
      flash(`"${m.title}" completed.`)
      load()
    } catch (err) { setError(err.message) }
  }

  async function updateIncident(inc, patch) {
    try {
      const updated = await api(`/api/workspaces/${workspaceId}/incidents/${inc.id}`, { method: 'PATCH', body: patch })
      setSelectedIncident(updated)
      flash('Incident updated.')
      load()
    } catch (err) { setError(err.message) }
  }

  async function escalateIncident(inc) {
    try {
      const updated = await api(`/api/workspaces/${workspaceId}/incidents/${inc.id}/escalate`, { method: 'POST', body: {} })
      setSelectedIncident(updated)
      flash(`Escalated to ${updated.escalated_to}.`)
      load()
    } catch (err) { setError(err.message) }
  }

  async function generateHandover() {
    setError('')
    try {
      setHandover(await api(`/api/workspaces/${workspaceId}/handover`))
    } catch (err) { setError(err.message) }
  }

  if (loading) return <div className="loading"><span className="spinner" />Opening workspace…</div>
  if (!ws) return <div className="page wrap"><div className="error">{error || 'Workspace not found.'}</div><button className="btn btn-ghost" onClick={onBack}>← Back</button></div>

  const openIncidents = incidents.filter((i) => !['resolved', 'closed'].includes(i.status))
  const tabs = ['overview', 'plan', 'config', 'incidents', 'knowledge', 'comms']
  if (isStaff) tabs.push('handover')

  return (
    <div className="page wrap">
      <button className="btn btn-ghost btn-small" onClick={onBack}>← All workspaces</button>
      {ws.is_demo && <div className="demo-banner"><b>Demo data:</b> {ws.company} is a fictional demo customer. Anything you change here is real activity in this demo database.</div>}
      <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap', marginTop: 12 }}>
        <h1 style={{ margin: 0 }}>{ws.company}</h1>
        <span className="badge badge-violet">{PHASE_LABEL[ws.status] || ws.status}</span>
        {health && <HealthBadge health={health.health} />}
        <span className="badge badge-grey">{ws.plan} plan</span>
      </div>
      <p className="sub">Contact: {ws.contact_name} · {ws.contact_email} · Owner: {ws.owner || 'unassigned'} · Target go-live: {ws.target_go_live || 'not set'}</p>
      {error && <div className="error">{error}</div>}
      {notice && <div className="success">{notice}</div>}

      <div className="tabs">
        {tabs.map((t) => (
          <button key={t} className={tab === t ? 'active' : ''} onClick={() => setTab(t)}>
            {t === 'overview' && 'Overview'}
            {t === 'plan' && `Plan (${milestones.length})`}
            {t === 'config' && `Config (${config.length})`}
            {t === 'incidents' && `Incidents (${openIncidents.length} open)`}
            {t === 'knowledge' && 'Knowledge base'}
            {t === 'comms' && `Comms (${comms.length})`}
            {t === 'handover' && 'Handover'}
          </button>
        ))}
      </div>

      {tab === 'overview' && health && (
        <div>
          <div className="kpis">
            <div className="card kpi"><div className="num">{health.progress.percent}%</div><div className="lbl">onboarding complete ({health.progress.completed}/{health.progress.total} milestones)</div><div className="progress" style={{ marginTop: 8 }}><div style={{ width: `${health.progress.percent}%` }} /></div></div>
            <div className="card kpi"><div className="num">{health.open_incidents}</div><div className="lbl">open incidents ({health.open_critical_incidents} critical)</div></div>
            <div className="card kpi"><div className="num">{health.overdue_milestones.length}</div><div className="lbl">overdue milestones</div></div>
            <div className="card kpi"><div className="num">{health.health_score}</div><div className="lbl">health score / 100</div></div>
          </div>
          {health.overdue_milestones.length > 0 && (
            <div className="card" style={{ marginBottom: 14 }}>
              <h3>Overdue</h3>
              {health.overdue_milestones.map((m) => <p key={m.id}>⚠ {m.title} — was due {m.due_date}</p>)}
            </div>
          )}
          <div className="card">
            <h3>Recent activity</h3>
            {health.recent_activity.length === 0 && <p>No activity yet.</p>}
            {health.recent_activity.map((a) => (
              <p key={a.id} style={{ fontSize: '0.9rem' }}><b>{a.actor}</b> {a.action}d {a.entity} — {a.detail} <span style={{ color: 'var(--muted)' }}>({new Date(a.created_at).toLocaleString()})</span></p>
            ))}
          </div>
          <div className="card" style={{ marginTop: 14 }}>
            <h3>The customer journey</h3>
            <p>Kickoff → Configuration → Integration test → Training → Go-live → Support. This workspace is at <b>{PHASE_LABEL[ws.status]}</b>.</p>
            <button className="btn btn-ghost btn-small" onClick={() => setTab('plan')}>View the plan →</button>
          </div>
        </div>
      )}

      {tab === 'plan' && (
        <div>
          <div className="toolbar">
            <span style={{ color: 'var(--muted)', fontSize: '0.92rem' }}>Milestones complete only with evidence, and only once their dependency is done — the server enforces both.</span>
            {isStaff && <button className="btn btn-small" onClick={() => { setShowForm('milestone'); setForm({}) }}>+ Add milestone</button>}
          </div>
          {showForm === 'milestone' && (
            <form className="card" onSubmit={submitForm} style={{ marginBottom: 14 }}>
              <div className="form-grid">
                <div className="full"><label>Title</label><input type="text" required value={form.title || ''} onChange={(e) => setForm({ ...form, title: e.target.value })} /></div>
                <div><label>Phase</label><select value={form.phase || 'implementation'} onChange={(e) => setForm({ ...form, phase: e.target.value })}><option value="kickoff">Kickoff</option><option value="configuration">Configuration</option><option value="integration">Integration</option><option value="training">Training</option><option value="go_live">Go-live</option><option value="implementation">Implementation</option></select></div>
                <div><label>Due date</label><input type="date" value={form.due_date || ''} onChange={(e) => setForm({ ...form, due_date: e.target.value })} /></div>
                <div className="full"><label>Acceptance criteria</label><textarea value={form.acceptance_criteria || ''} onChange={(e) => setForm({ ...form, acceptance_criteria: e.target.value })} placeholder="What must be true for this milestone to count as done?" /></div>
                <div className="full"><label>Description</label><textarea value={form.description || ''} onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
              </div>
              <div style={{ marginTop: 12, display: 'flex', gap: 8 }}><button className="btn btn-small" type="submit">Add milestone</button><button type="button" className="btn btn-ghost btn-small" onClick={() => setShowForm(null)}>Cancel</button></div>
            </form>
          )}
          {milestones.map((m) => (
            <div className="card" key={m.id} style={{ marginBottom: 12 }}>
              <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
                <h3 style={{ margin: 0 }}>{m.title}</h3>
                <span className={`badge ${m.status === 'completed' ? 'badge-green' : m.status === 'blocked' ? 'badge-red' : m.overdue ? 'badge-amber' : 'badge-grey'}`}>{m.status.replace('_', ' ')}{m.overdue ? ' · overdue' : ''}</span>
                {m.depends_on_id && <span className="badge badge-violet">depends on #{m.depends_on_id}</span>}
                {m.due_date && <span style={{ color: 'var(--muted)', fontSize: '0.88rem' }}>due {m.due_date}</span>}
              </div>
              {m.acceptance_criteria && <p><b>Acceptance criteria:</b> {m.acceptance_criteria}</p>}
              {m.description && <p>{m.description}</p>}
              {m.evidence && <p><b>Evidence:</b> {m.evidence}</p>}
              {m.checklist.length > 0 && (
                <div>{m.checklist.map((c) => <p key={c.id} style={{ margin: '4px 0' }}>{c.done ? '☑' : '☐'} {c.title} <span style={{ color: 'var(--muted)' }}>— {c.owner || 'unassigned'}</span></p>)}</div>
              )}
              {isStaff && m.status !== 'completed' && (
                <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
                  <input type="text" placeholder="Completion evidence (required)" style={{ flex: 1, minWidth: 220 }}
                    onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); completeMilestone(m, e.target.value) } }} />
                  <button className="btn btn-small" onClick={(e) => {
                    const input = e.target.parentElement.querySelector('input')
                    completeMilestone(m, input.value)
                  }}>Mark complete</button>
                </div>
              )}
            </div>
          ))}
          {milestones.length === 0 && <p>No milestones yet.</p>}
        </div>
      )}

      {tab === 'config' && (
        <div>
          <div className="toolbar">
            <span style={{ color: 'var(--muted)', fontSize: '0.92rem' }}>Secrets are encrypted at rest and only ever shown masked — even to admins. The full value is never sent to the browser.</span>
            {isStaff && <button className="btn btn-small" onClick={() => { setShowForm('config'); setForm({}) }}>+ Register config</button>}
          </div>
          {showForm === 'config' && (
            <form className="card" onSubmit={submitForm} style={{ marginBottom: 14 }}>
              <div className="form-grid">
                <div><label>Key</label><input type="text" required value={form.key || ''} onChange={(e) => setForm({ ...form, key: e.target.value })} placeholder="e.g. api_key" /></div>
                <div><label>Category</label><input type="text" value={form.category || ''} onChange={(e) => setForm({ ...form, category: e.target.value })} placeholder="integration" /></div>
                <div className="full"><label>Value</label><input type="text" required value={form.value || ''} onChange={(e) => setForm({ ...form, value: e.target.value })} /></div>
                <div className="full"><label>Description</label><input type="text" value={form.description || ''} onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
                <div className="full"><label><input type="checkbox" checked={!!form.is_secret} onChange={(e) => setForm({ ...form, is_secret: e.target.checked })} /> This is a secret (API key, password, token) — it will be masked everywhere</label></div>
              </div>
              <div style={{ marginTop: 12, display: 'flex', gap: 8 }}><button className="btn btn-small" type="submit">Register</button><button type="button" className="btn btn-ghost btn-small" onClick={() => setShowForm(null)}>Cancel</button></div>
            </form>
          )}
          <div className="card">
            {config.length === 0 && <p>No configuration registered yet.</p>}
            {config.map((c) => (
              <div className="list-row" key={c.id}>
                <div>
                  <h4><span className="mono">{c.key}</span> {c.is_secret && <span className="badge badge-amber">secret · masked</span>} <span className="badge badge-grey">{c.category}</span></h4>
                  <p className={c.is_secret ? 'masked' : 'mono'}>{c.value}</p>
                  {c.description && <p>{c.description}</p>}
                  <p>Last updated by {c.updated_by || '—'}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'incidents' && (
        <div>
          <div className="toolbar">
            <span style={{ color: 'var(--muted)', fontSize: '0.92rem' }}>P1/P2 auto-escalate to the right team with a response SLA. Customers see plain-language updates; internal notes stay staff-only.</span>
            <button className="btn btn-small" onClick={() => { setShowForm('incident'); setForm({}) }}>+ Log incident</button>
          </div>
          {showForm === 'incident' && (
            <form className="card" onSubmit={submitForm} style={{ marginBottom: 14 }}>
              <div className="form-grid">
                <div className="full"><label>Title</label><input type="text" required value={form.title || ''} onChange={(e) => setForm({ ...form, title: e.target.value })} /></div>
                <div><label>Severity</label><select value={form.severity || 'P3'} onChange={(e) => setForm({ ...form, severity: e.target.value })}><option value="P1">P1 — critical</option><option value="P2">P2 — high</option><option value="P3">P3 — medium</option><option value="P4">P4 — low</option></select></div>
                <div><label>Affected service</label><input type="text" value={form.affected_service || ''} onChange={(e) => setForm({ ...form, affected_service: e.target.value })} /></div>
                <div className="full"><label>Impact</label><textarea value={form.impact || ''} onChange={(e) => setForm({ ...form, impact: e.target.value })} /></div>
                <div className="full"><label>Customer-facing message (plain language)</label><textarea value={form.customer_message || ''} onChange={(e) => setForm({ ...form, customer_message: e.target.value })} /></div>
              </div>
              <div style={{ marginTop: 12, display: 'flex', gap: 8 }}><button className="btn btn-small" type="submit">Log incident</button><button type="button" className="btn btn-ghost btn-small" onClick={() => setShowForm(null)}>Cancel</button></div>
            </form>
          )}
          {selectedIncident ? (
            <div className="card">
              <button className="btn btn-ghost btn-small" onClick={() => setSelectedIncident(null)}>← All incidents</button>
              <h3 style={{ marginTop: 12 }}>{selectedIncident.title}</h3>
              <p>
                <span className={`badge ${SEV_BADGE[selectedIncident.severity]}`}>{selectedIncident.severity}</span>{' '}
                <span className="badge badge-grey">{selectedIncident.status}</span>{' '}
                {selectedIncident.escalated_to && <span className="badge badge-violet">escalated to {selectedIncident.escalated_to}</span>}{' '}
                {selectedIncident.escalation_overdue && <span className="badge badge-red">response SLA overdue</span>}
              </p>
              {selectedIncident.impact && <p><b>Impact:</b> {selectedIncident.impact}</p>}
              {selectedIncident.customer_message && <p><b>Customer update:</b> {selectedIncident.customer_message}</p>}
              {selectedIncident.workaround && <p><b>Workaround:</b> {selectedIncident.workaround}</p>}
              {selectedIncident.resolution && <p><b>Resolution:</b> {selectedIncident.resolution}</p>}
              {isStaff && selectedIncident.internal_notes && <p style={{ background: '#fff7e6', padding: 10, borderRadius: 8 }}><b>Internal notes (staff only):</b> {selectedIncident.internal_notes}</p>}
              {selectedIncident.runbook_article_id && <p>📖 Linked runbook: <a href="#" onClick={(e) => { e.preventDefault(); setTab('knowledge') }}>KB article #{selectedIncident.runbook_article_id}</a></p>}
              <h4>Timeline</h4>
              <div className="timeline">
                {selectedIncident.events.map((ev) => (
                  <div className={`ev ${!ev.visible_to_customer ? 'internal' : ''}`} key={ev.id}>
                    <div>{ev.message}</div>
                    <div className="who">{ev.author} · {ev.kind} · {new Date(ev.created_at).toLocaleString()} {!ev.visible_to_customer && '· internal only'}</div>
                  </div>
                ))}
              </div>
              {isStaff && !['resolved', 'closed'].includes(selectedIncident.status) && (
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 14 }}>
                  <button className="btn btn-small" onClick={() => {
                    const r = prompt('Resolution note (required to resolve):')
                    if (r) updateIncident(selectedIncident, { status: 'resolved', resolution: r })
                  }}>Resolve…</button>
                  <button className="btn btn-ghost btn-small" onClick={() => updateIncident(selectedIncident, { status: 'investigating' })}>Mark investigating</button>
                  <button className="btn btn-ghost btn-small" onClick={() => escalateIncident(selectedIncident)}>Escalate</button>
                </div>
              )}
            </div>
          ) : (
            <div className="card">
              {incidents.length === 0 && <p>No incidents yet.</p>}
              {incidents.map((inc) => (
                <div className="list-row" key={inc.id}>
                  <div>
                    <h4>{inc.title}</h4>
                    <p>{inc.customer_message || inc.impact || '—'}</p>
                    <p>{new Date(inc.created_at).toLocaleString()} {inc.escalated_to && `· escalated to ${inc.escalated_to}`} {inc.escalation_overdue && '· ⚠ response SLA overdue'}</p>
                  </div>
                  <div className="row-actions">
                    <span className={`badge ${SEV_BADGE[inc.severity]}`}>{inc.severity}</span>
                    <span className="badge badge-grey">{inc.status}</span>
                    <button className="btn btn-ghost btn-small" onClick={() => setSelectedIncident(inc)}>Open</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'knowledge' && (
        <div>
          <div className="toolbar">
            <input type="text" placeholder="Search troubleshooting articles & runbooks…" value={kbQuery}
              onChange={(e) => searchKb(e.target.value)} style={{ maxWidth: 420 }} />
          </div>
          {kb.length === 0 && <p>No articles match “{kbQuery}”.</p>}
          <div className="cards">
            {kb.map((a) => (
              <div className="card" key={a.id}>
                <h3>{a.title}</h3>
                <p>{a.body.slice(0, 220)}{a.body.length > 220 ? '…' : ''}</p>
                <p className="meta">{a.category} {a.is_runbook && '· 📖 runbook'} · {a.helpful_count} found this helpful · tags: {a.tags || '—'}</p>
                <button className="btn btn-ghost btn-small" style={{ marginTop: 8 }}
                  onClick={async () => { await api(`/api/kb/${a.id}/helpful`, { method: 'POST' }); load() }}>
                  👍 Helpful
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'comms' && (
        <div>
          <div className="toolbar">
            <span style={{ color: 'var(--muted)', fontSize: '0.92rem' }}>Status updates, meeting notes, decisions, blockers and assumptions — the record a BA recruiter looks for.</span>
            {isStaff && <button className="btn btn-small" onClick={() => { setShowForm('comm'); setForm({}) }}>+ Log communication</button>}
          </div>
          {showForm === 'comm' && (
            <form className="card" onSubmit={submitForm} style={{ marginBottom: 14 }}>
              <div className="form-grid">
                <div><label>Type</label><select value={form.kind || 'status_update'} onChange={(e) => setForm({ ...form, kind: e.target.value })}><option value="status_update">Status update</option><option value="meeting_note">Meeting note</option><option value="decision">Decision</option><option value="blocker">Blocker</option><option value="assumption">Assumption</option><option value="action_item">Action item</option></select></div>
                <div><label>Title</label><input type="text" required value={form.title || ''} onChange={(e) => setForm({ ...form, title: e.target.value })} /></div>
                <div className="full"><label>Details</label><textarea required value={form.body || ''} onChange={(e) => setForm({ ...form, body: e.target.value })} /></div>
                <div className="full"><label><input type="checkbox" checked={form.visible_to_customer !== false} onChange={(e) => setForm({ ...form, visible_to_customer: e.target.checked })} /> Visible to the customer</label></div>
              </div>
              <div style={{ marginTop: 12, display: 'flex', gap: 8 }}><button className="btn btn-small" type="submit">Log it</button><button type="button" className="btn btn-ghost btn-small" onClick={() => setShowForm(null)}>Cancel</button></div>
            </form>
          )}
          <div className="card">
            {comms.length === 0 && <p>No communications logged yet.</p>}
            {comms.map((c) => (
              <div className="list-row" key={c.id}>
                <div>
                  <h4>{c.title}</h4>
                  <p>{c.body}</p>
                  <p>{c.author} · {new Date(c.created_at).toLocaleString()} {!c.visible_to_customer && '· internal only'}</p>
                </div>
                <span className="badge badge-violet">{c.kind.replace('_', ' ')}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'handover' && isStaff && (
        <div>
          <p style={{ color: 'var(--muted)' }}>Generates the go-live + support handover summary from live workspace data — milestones, incidents, config count and comms. Secrets are never included.</p>
          <button className="btn" onClick={generateHandover}>Generate handover summary</button>
          {handover && (
            <div style={{ marginTop: 16 }}>
              <p>Generated in <b>{handover.generation_ms} ms</b> · {handover.progress.completed}/{handover.progress.total} milestones complete · {handover.incidents_resolved} incidents resolved, {handover.incidents_open} open</p>
              <pre className="handover">{handover.markdown}</pre>
              <button className="btn btn-ghost btn-small" style={{ marginTop: 10 }}
                onClick={() => {
                  const blob = new Blob([handover.markdown], { type: 'text/markdown' })
                  const url = URL.createObjectURL(blob)
                  const a = document.createElement('a')
                  a.href = url
                  a.download = `${ws.company.replace(/\s+/g, '_')}_handover.md`
                  a.click()
                  URL.revokeObjectURL(url)
                }}>
                ⬇ Download as .md
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
