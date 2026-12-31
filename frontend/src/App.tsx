import React, { useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Boxes,
  CheckCircle2,
  Cpu,
  DollarSign,
  FlaskConical,
  FolderKanban,
  LogOut,
  Play,
  RefreshCw,
  Settings,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, getAuthToken, setAuthToken } from './services/api'

type Tab =
  | 'overview'
  | 'projects'
  | 'models'
  | 'monitoring'
  | 'evaluations'
  | 'comparison'
  | 'cost'
  | 'incidents'
  | 'alerts'
  | 'audit'
  | 'settings'

const NAV_ITEMS: { id: Tab; label: string; icon: React.ComponentType<any> }[] = [
  { id: 'overview', label: 'Overview', icon: BarChart3 },
  { id: 'projects', label: 'Projects', icon: FolderKanban },
  { id: 'models', label: 'Model Registry', icon: Cpu },
  { id: 'monitoring', label: 'Live Monitoring', icon: Activity },
  { id: 'evaluations', label: 'Quality Evaluation', icon: FlaskConical },
  { id: 'comparison', label: 'Model Comparison', icon: Boxes },
  { id: 'cost', label: 'Cost Intelligence', icon: DollarSign },
  { id: 'incidents', label: 'Incidents', icon: AlertTriangle },
  { id: 'alerts', label: 'Alerts', icon: Bell },
  { id: 'audit', label: 'Audit Logs', icon: ShieldCheck },
  { id: 'settings', label: 'Settings', icon: Settings },
]

function Badge({ text, tone = 'slate' }: { text: string; tone?: string }) {
  const map: Record<string, string> = {
    green: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    red: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    amber: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    indigo: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
    slate: 'bg-slate-800 text-slate-300 border-slate-700',
  }
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs border ${map[tone] || map.slate}`}>
      {text}
    </span>
  )
}

export default function App() {
  const [auth, setAuth] = useState<any>(null)
  const [authMode, setAuthMode] = useState<'login' | 'register'>('register')
  const [authForm, setAuthForm] = useState({ email: '', password: '', full_name: '', organization_name: '' })
  const [authError, setAuthError] = useState('')
  const [tab, setTab] = useState<Tab>('overview')
  const [loading, setLoading] = useState(false)
  const [toast, setToast] = useState<string>('')

  const [summary, setSummary] = useState<any>(null)
  const [projects, setProjects] = useState<any[]>([])
  const [models, setModels] = useState<any[]>([])
  const [requests, setRequests] = useState<any[]>([])
  const [datasets, setDatasets] = useState<any[]>([])
  const [evaluations, setEvaluations] = useState<any[]>([])
  const [baselines, setBaselines] = useState<any[]>([])
  const [incidents, setIncidents] = useState<any[]>([])
  const [alertsData, setAlertsData] = useState<any>({ alerts: [], rules: [] })
  const [auditLogs, setAuditLogs] = useState<any[]>([])
  const [auditVerify, setAuditVerify] = useState<any>(null)
  const [pricing, setPricing] = useState<any[]>([])

  const [newProject, setNewProject] = useState({ name: '', description: '' })
  const [newModel, setNewModel] = useState({
    project_id: '',
    name: '',
    provider: 'synthetic',
    model_identifier: 'support-llm-v1',
    environment: 'staging',
    reported_version: '1.0.0',
  })

  const notify = (msg: string) => {
    setToast(msg)
    setTimeout(() => setToast(''), 4000)
  }

  const loadAll = async () => {
    if (!getAuthToken()) return
    setLoading(true)
    try {
      const [sumRes, pRes, mRes, reqRes, dsRes, evRes, bRes, incRes, alRes, audRes, prRes] = await Promise.all([
        api.get('/monitor/summary'),
        api.get('/projects'),
        api.get('/models'),
        api.get('/monitor/requests?limit=40'),
        api.get('/evaluations/datasets'),
        api.get('/evaluations'),
        api.get('/baselines'),
        api.get('/incidents'),
        api.get('/alerts'),
        api.get('/audit-logs?limit=50'),
        api.get('/pricing'),
      ])
      setSummary(sumRes.data)
      setProjects(pRes.data)
      setModels(mRes.data)
      setRequests(reqRes.data)
      setDatasets(dsRes.data)
      setEvaluations(evRes.data)
      setBaselines(bRes.data)
      setIncidents(incRes.data)
      setAlertsData(alRes.data)
      setAuditLogs(audRes.data)
      setPricing(prRes.data)
      if (!newModel.project_id && pRes.data.length > 0) {
        setNewModel((prev) => ({ ...prev, project_id: pRes.data[0].id }))
      }
    } catch (err: any) {
      if (err?.response?.status === 401) {
        setAuthToken(null)
        setAuth(null)
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (getAuthToken()) {
      api
        .get('/auth/me')
        .then((res) => {
          setAuth(res.data)
          loadAll()
        })
        .catch(() => setAuthToken(null))
    }
  }, [])

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setAuthError('')
    try {
      const endpoint = authMode === 'login' ? '/auth/login' : '/auth/register'
      const res = await api.post(endpoint, authForm)
      setAuthToken(res.data.access_token)
      setAuth({ user: res.data.user, organization: res.data.organization })
      await loadAll()
    } catch (err: any) {
      setAuthError(err?.response?.data?.detail || 'Authentication failed.')
    }
  }

  const handleLogout = () => {
    setAuthToken(null)
    setAuth(null)
  }

  const runDemo = async (scenario: string) => {
    try {
      const res = await api.post('/demo/run', { scenario })
      notify(res.data.message)
      await loadAll()
    } catch (err: any) {
      notify(err?.response?.data?.detail || 'Demo scenario failed')
    }
  }

  const createProject = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newProject.name.trim()) return
    await api.post('/projects', newProject)
    setNewProject({ name: '', description: '' })
    notify('Project created successfully.')
    await loadAll()
  }

  const createModel = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newModel.name.trim() || !newModel.project_id) return
    await api.post('/models', newModel)
    setNewModel((prev) => ({ ...prev, name: '' }))
    notify('Model endpoint registered.')
    await loadAll()
  }

  const updateIncidentStatus = async (id: string, status: string) => {
    await api.patch(`/incidents/${id}`, { status })
    notify(`Incident marked as ${status}.`)
    await loadAll()
  }

  const verifyAudit = async () => {
    const res = await api.post('/audit-logs/verify')
    setAuditVerify(res.data)
    notify(res.data.valid ? 'Audit hash chain verified!' : 'Audit chain integrity broken!')
  }

  if (!auth) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center p-4">
        <div className="w-full max-w-md card shadow-2xl">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-10 h-10 rounded-lg bg-brand-600 flex items-center justify-center">
              <Activity className="w-6 h-6 text-white" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-white">ModelWatch AI</h1>
              <p className="text-xs text-slate-400">AI Model Reliability & Observability</p>
            </div>
          </div>

          <div className="flex gap-2 mb-5 bg-slate-950 p-1 rounded-lg border border-slate-800">
            <button
              className={`flex-1 py-1.5 text-sm rounded-md ${authMode === 'register' ? 'bg-brand-600 text-white' : 'text-slate-400'}`}
              onClick={() => setAuthMode('register')}
            >
              Create Account
            </button>
            <button
              className={`flex-1 py-1.5 text-sm rounded-md ${authMode === 'login' ? 'bg-brand-600 text-white' : 'text-slate-400'}`}
              onClick={() => setAuthMode('login')}
            >
              Sign In
            </button>
          </div>

          <form onSubmit={handleAuthSubmit} className="space-y-3">
            {authMode === 'register' && (
              <>
                <input
                  className="input-field"
                  placeholder="Full Name"
                  value={authForm.full_name}
                  onChange={(e) => setAuthForm({ ...authForm, full_name: e.target.value })}
                  required
                />
                <input
                  className="input-field"
                  placeholder="Organization Name (optional)"
                  value={authForm.organization_name}
                  onChange={(e) => setAuthForm({ ...authForm, organization_name: e.target.value })}
                />
              </>
            )}
            <input
              className="input-field"
              type="email"
              placeholder="Email address"
              value={authForm.email}
              onChange={(e) => setAuthForm({ ...authForm, email: e.target.value })}
              required
            />
            <input
              className="input-field"
              type="password"
              placeholder="Password (min 6 chars)"
              value={authForm.password}
              onChange={(e) => setAuthForm({ ...authForm, password: e.target.value })}
              required
            />
            {authError && <p className="text-xs text-rose-400">{authError}</p>}
            <button type="submit" className="btn-primary w-full py-2.5">
              {authMode === 'login' ? 'Sign In to Dashboard' : 'Create Workspace'}
            </button>
          </form>
        </div>
      </div>
    )
  }

  const m = summary?.metrics
  const reliability = m?.reliability

  return (
    <div className="min-h-screen flex bg-slate-950 text-slate-100">
      {/* Sidebar */}
      <aside className="w-60 shrink-0 bg-slate-900 border-r border-slate-800 flex flex-col">
        <div className="p-4 border-b border-slate-800 flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-brand-600 flex items-center justify-center">
            <Activity className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="font-semibold text-sm text-white">ModelWatch AI</div>
            <div className="text-[11px] text-slate-400 truncate max-w-[140px]">{auth.organization?.name}</div>
          </div>
        </div>
        <nav className="flex-1 p-2 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition ${
                tab === id
                  ? 'bg-brand-600/20 text-brand-400 border border-brand-500/30'
                  : 'text-slate-400 hover:bg-slate-800 hover:text-slate-200'
              }`}
            >
              <Icon className="w-4 h-4" />
              {label}
            </button>
          ))}
        </nav>
        <div className="p-3 border-t border-slate-800 flex items-center justify-between">
          <div className="truncate">
            <div className="text-xs font-medium text-slate-200 truncate">{auth.user?.full_name}</div>
            <div className="text-[11px] text-slate-500 truncate">{auth.user?.email}</div>
          </div>
          <button onClick={handleLogout} title="Logout" className="p-1.5 text-slate-400 hover:text-rose-400">
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto p-6">
        <div className="max-w-7xl mx-auto space-y-6">
          {/* Header */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-2xl font-bold text-white capitalize">{tab.replace('_', ' ')}</h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Real database metrics •{' '}
                {m?.data_source === 'synthetic_demo' ? (
                  <span className="text-amber-400 font-medium">Includes clearly labelled Synthetic Demo Data</span>
                ) : (
                  <span>Live Monitoring</span>
                )}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {toast && (
                <div className="bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs px-3 py-1.5 rounded-lg">
                  {toast}
                </div>
              )}
              <button onClick={loadAll} className="btn-secondary flex items-center gap-1.5">
                <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
                Refresh
              </button>
            </div>
          </div>

          {/* OVERVIEW */}
          {tab === 'overview' && (
            <>
              <div className="card bg-slate-900/80 border-amber-500/30">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 text-sm font-semibold text-amber-300">
                      <Play className="w-4 h-4" /> Synthetic Demonstration Scenarios (TEST 1–6)
                    </div>
                    <p className="text-xs text-slate-400 mt-0.5">
                      Trigger controlled backend simulations saved directly into the database.
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button onClick={() => runDemo('normal')} className="btn-secondary text-xs">1. Normal Traffic</button>
                    <button onClick={() => runDemo('slow_latency')} className="btn-secondary text-xs">2. Slow Latency</button>
                    <button onClick={() => runDemo('api_failures')} className="btn-secondary text-xs">3. API Failures</button>
                    <button onClick={() => runDemo('quality_degradation')} className="btn-secondary text-xs">4. Quality Drop</button>
                    <button onClick={() => runDemo('version_change')} className="btn-secondary text-xs">5. Version Change</button>
                    <button onClick={() => runDemo('cost_spike')} className="btn-secondary text-xs">6. Cost Spike</button>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-2 lg:grid-cols-6 gap-4">
                <div className="card"><div className="text-xs text-slate-400">Requests</div><div className="text-2xl font-bold mt-1">{m?.total_requests ?? 0}</div></div>
                <div className="card"><div className="text-xs text-slate-400">Reliability Score</div><div className="text-2xl font-bold text-indigo-400 mt-1">{reliability?.overall_score ?? '--'}/100</div></div>
                <div className="card"><div className="text-xs text-slate-400">Avg Latency</div><div className="text-2xl font-bold mt-1">{m?.avg_latency_ms ?? 0} ms</div></div>
                <div className="card"><div className="text-xs text-slate-400">Error Rate</div><div className={`text-2xl font-bold mt-1 ${(m?.error_rate ?? 0) > 5 ? 'text-rose-400' : 'text-emerald-400'}`}>{m?.error_rate ?? 0}%</div></div>
                <div className="card"><div className="text-xs text-slate-400">Est. Total Cost</div><div className="text-2xl font-bold text-amber-300 mt-1">${(m?.estimated_total_cost ?? 0).toFixed(4)}</div></div>
                <div className="card"><div className="text-xs text-slate-400">Active Incidents</div><div className="text-2xl font-bold text-rose-400 mt-1">{m?.active_incidents ?? 0}</div></div>
              </div>

              {reliability && (
                <div className="card">
                  <h3 className="font-semibold text-sm mb-2">Explainable Reliability Score</h3>
                  <p className="text-xs text-slate-400 mb-3">{reliability.formula}</p>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
                    <div className="bg-slate-950 p-3 rounded-lg border border-slate-800">Availability (30%): <strong className="text-white">{reliability.components.availability}</strong></div>
                    <div className="bg-slate-950 p-3 rounded-lg border border-slate-800">Latency (25%): <strong className="text-white">{reliability.components.latency}</strong></div>
                    <div className="bg-slate-950 p-3 rounded-lg border border-slate-800">Error Rate (25%): <strong className="text-white">{reliability.components.error_rate}</strong></div>
                    <div className="bg-slate-950 p-3 rounded-lg border border-slate-800">Quality (20%): <strong className="text-white">{reliability.components.evaluation_quality}</strong></div>
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="card h-72">
                  <h3 className="font-semibold text-sm mb-3">Latency Trend (ms)</h3>
                  <ResponsiveContainer width="100%" height="85%">
                    <LineChart data={summary?.timeline || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                      <YAxis stroke="#64748b" fontSize={11} />
                      <Tooltip contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155' }} />
                      <Line type="monotone" dataKey="latency_ms" stroke="#6366f1" strokeWidth={2} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <div className="card h-72">
                  <h3 className="font-semibold text-sm mb-3">Estimated Cost Trend (USD)</h3>
                  <ResponsiveContainer width="100%" height="85%">
                    <AreaChart data={summary?.timeline || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                      <YAxis stroke="#64748b" fontSize={11} />
                      <Tooltip contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155' }} />
                      <Area type="monotone" dataKey="cost" stroke="#f59e0b" fill="#f59e0b33" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="card">
                  <h3 className="font-semibold text-sm mb-3">Recent Alerts</h3>
                  {(summary?.recent_alerts || []).length === 0 ? (
                    <p className="text-xs text-slate-500">No alerts triggered yet. Run a demo scenario above.</p>
                  ) : (
                    <div className="space-y-2">
                      {summary.recent_alerts.map((a: any) => (
                        <div key={a.id} className="flex items-center justify-between text-xs bg-slate-950 p-2.5 rounded-lg border border-slate-800">
                          <span className="truncate">{a.title}</span>
                          <Badge text={a.severity} tone={a.severity === 'critical' ? 'red' : 'amber'} />
                        </div>
                      ))}
                    </div>
                  )}
                </div>
                <div className="card">
                  <h3 className="font-semibold text-sm mb-3">Recent Audit Activity</h3>
                  <div className="space-y-2">
                    {(summary?.recent_activity || []).map((e: any) => (
                      <div key={e.id} className="flex items-center justify-between text-xs bg-slate-950 p-2.5 rounded-lg border border-slate-800">
                        <span className="font-mono text-indigo-300">{e.action}</span>
                        <span className="text-slate-500">{e.actor_email}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </>
          )}

          {/* PROJECTS */}
          {tab === 'projects' && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              <form onSubmit={createProject} className="card space-y-3 h-fit">
                <h3 className="font-semibold text-sm">Create Project</h3>
                <input className="input-field" placeholder="Project name" value={newProject.name} onChange={(e) => setNewProject({ ...newProject, name: e.target.value })} required />
                <textarea className="input-field" placeholder="Description" value={newProject.description} onChange={(e) => setNewProject({ ...newProject, description: e.target.value })} />
                <button className="btn-primary w-full" type="submit">Create Project</button>
              </form>
              <div className="lg:col-span-2 grid gap-3">
                {projects.map((p) => (
                  <div key={p.id} className="card flex items-center justify-between">
                    <div>
                      <div className="font-semibold text-white flex items-center gap-2">
                        {p.name} {p.is_demo && <Badge text="Synthetic Demo" tone="amber" />}
                      </div>
                      <div className="text-xs text-slate-400 mt-0.5">{p.description || 'No description'}</div>
                    </div>
                    <Badge text={`${p.model_count} model(s)`} tone="indigo" />
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* MODELS */}
          {tab === 'models' && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              <form onSubmit={createModel} className="card space-y-3 h-fit">
                <h3 className="font-semibold text-sm">Register Model Endpoint</h3>
                <select className="input-field" value={newModel.project_id} onChange={(e) => setNewModel({ ...newModel, project_id: e.target.value })}>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>{p.name}</option>
                  ))}
                </select>
                <input className="input-field" placeholder="Model name" value={newModel.name} onChange={(e) => setNewModel({ ...newModel, name: e.target.value })} required />
                <input className="input-field" placeholder="Model identifier" value={newModel.model_identifier} onChange={(e) => setNewModel({ ...newModel, model_identifier: e.target.value })} required />
                <select className="input-field" value={newModel.environment} onChange={(e) => setNewModel({ ...newModel, environment: e.target.value })}>
                  <option value="development">development</option>
                  <option value="staging">staging</option>
                  <option value="production">production</option>
                </select>
                <button className="btn-primary w-full" type="submit">Register Model</button>
              </form>
              <div className="lg:col-span-2 grid gap-3">
                {models.map((mod) => (
                  <div key={mod.id} className="card flex items-center justify-between">
                    <div>
                      <div className="font-semibold text-white">{mod.name}</div>
                      <div className="text-xs text-slate-400 mt-0.5">{mod.provider} / {mod.model_identifier} • v{mod.reported_version}</div>
                    </div>
                    <div className="flex gap-2">
                      <Badge text={mod.environment} tone="indigo" />
                      {mod.is_synthetic && <Badge text="Synthetic" tone="amber" />}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* LIVE MONITORING */}
          {tab === 'monitoring' && (
            <div className="card overflow-x-auto">
              <div className="flex justify-between items-center mb-3">
                <h3 className="font-semibold text-sm">Recent Monitored Requests</h3>
                <div className="text-xs text-slate-400">P50: {m?.p50_latency_ms}ms | P95: {m?.p95_latency_ms}ms | P99: {m?.p99_latency_ms}ms</div>
              </div>
              <table className="w-full text-xs text-left">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2">Request ID</th>
                    <th>Status</th>
                    <th>Latency</th>
                    <th>Tokens</th>
                    <th>Est. Cost</th>
                    <th>Version</th>
                    <th>Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {requests.map((r) => (
                    <tr key={r.id}>
                      <td className="py-2 font-mono text-slate-300">{r.request_id}</td>
                      <td><Badge text={r.status} tone={r.status === 'success' ? 'green' : 'red'} /></td>
                      <td>{r.latency_ms} ms</td>
                      <td>{r.input_tokens + r.output_tokens}</td>
                      <td>${r.estimated_cost.toFixed(5)}</td>
                      <td>v{r.reported_model_version}</td>
                      <td>{r.is_synthetic ? <Badge text="Synthetic" tone="amber" /> : <Badge text="Live" tone="green" />}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* EVALUATIONS & COMPARISON */}
          {(tab === 'evaluations' || tab === 'comparison') && (
            <div className="space-y-4">
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="card h-64">
                  <h3 className="font-semibold text-sm mb-3">Evaluation Score Trend</h3>
                  <ResponsiveContainer width="100%" height="85%">
                    <BarChart data={summary?.quality_trend || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                      <YAxis domain={[0, 100]} stroke="#64748b" fontSize={11} />
                      <Tooltip contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155' }} />
                      <Bar dataKey="score" fill="#6366f1" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div className="card">
                  <h3 className="font-semibold text-sm mb-3">Drift & Baseline Tracking</h3>
                  {baselines.length === 0 ? (
                    <p className="text-xs text-slate-500">Run evaluations to establish a baseline.</p>
                  ) : (
                    <div className="space-y-2">
                      {baselines.map((b) => (
                        <div key={b.id} className="bg-slate-950 p-3 rounded-lg border border-slate-800 flex items-center justify-between text-xs">
                          <div>
                            <div className="font-medium text-white">{b.metric_name}</div>
                            <div className="text-slate-400">Baseline: {b.baseline_value} → Current: {b.current_value} (Δ {b.difference})</div>
                          </div>
                          <Badge text={b.drift_detected ? 'Drift Detected' : 'Stable'} tone={b.drift_detected ? 'red' : 'green'} />
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
              <div className="card overflow-x-auto">
                <h3 className="font-semibold text-sm mb-3">Evaluation Runs ({datasets.length} dataset(s))</h3>
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr><th className="py-2">Time</th><th>Score</th><th>Pass Rate</th><th>Passed/Total</th><th>Delta vs Baseline</th><th>Version</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {evaluations.map((ev) => (
                      <tr key={ev.id}>
                        <td className="py-2">{new Date(ev.created_at).toLocaleTimeString()}</td>
                        <td className="font-semibold">{ev.score}/100</td>
                        <td>{ev.pass_rate}%</td>
                        <td>{ev.passed_cases}/{ev.total_cases}</td>
                        <td>{ev.score_delta !== null ? `${ev.score_delta > 0 ? '+' : ''}${ev.score_delta}` : '--'}</td>
                        <td>v{ev.reported_model_version}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* COST */}
          {tab === 'cost' && (
            <div className="space-y-4">
              <div className="grid grid-cols-3 gap-4">
                <div className="card"><div className="text-xs text-slate-400">Input Tokens</div><div className="text-2xl font-bold">{m?.input_tokens ?? 0}</div></div>
                <div className="card"><div className="text-xs text-slate-400">Output Tokens</div><div className="text-2xl font-bold">{m?.output_tokens ?? 0}</div></div>
                <div className="card"><div className="text-xs text-slate-400">Est. Total Cost</div><div className="text-2xl font-bold text-amber-300">${(m?.estimated_total_cost ?? 0).toFixed(5)}</div></div>
              </div>
              <div className="card overflow-x-auto">
                <h3 className="font-semibold text-sm mb-3">Configurable Provider Pricing Table</h3>
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr><th className="py-2">Provider</th><th>Model</th><th>Input $/1k</th><th>Output $/1k</th><th>Notes</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {pricing.map((p) => (
                      <tr key={p.id}>
                        <td className="py-2 font-medium">{p.provider}</td>
                        <td className="font-mono">{p.model_identifier}</td>
                        <td>${p.input_cost_per_1k}</td>
                        <td>${p.output_cost_per_1k}</td>
                        <td className="text-slate-400">{p.notes}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* INCIDENTS */}
          {tab === 'incidents' && (
            <div className="space-y-3">
              {incidents.length === 0 ? (
                <div className="card text-xs text-slate-500">No incidents recorded yet.</div>
              ) : (
                incidents.map((inc) => (
                  <div key={inc.id} className="card flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-sm text-white">{inc.title}</span>
                        <Badge text={inc.severity} tone={inc.severity === 'critical' ? 'red' : inc.severity === 'high' ? 'amber' : 'indigo'} />
                        <Badge text={inc.status} tone={inc.status === 'resolved' ? 'green' : 'slate'} />
                      </div>
                      <p className="text-xs text-slate-400 mt-1">{inc.description}</p>
                    </div>
                    <div className="flex gap-2">
                      {inc.status !== 'investigating' && inc.status !== 'resolved' && (
                        <button onClick={() => updateIncidentStatus(inc.id, 'investigating')} className="btn-secondary text-xs">Investigate</button>
                      )}
                      {inc.status !== 'resolved' && (
                        <button onClick={() => updateIncidentStatus(inc.id, 'resolved')} className="btn-primary text-xs">Resolve</button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {/* ALERTS */}
          {tab === 'alerts' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="card">
                <h3 className="font-semibold text-sm mb-3">Active Alert Rules</h3>
                <div className="space-y-2">
                  {(alertsData.rules || []).map((r: any) => (
                    <div key={r.id} className="bg-slate-950 p-3 rounded-lg border border-slate-800 text-xs flex justify-between">
                      <div>
                        <div className="font-medium text-white">{r.name}</div>
                        <div className="text-slate-400">{r.metric} {r.operator} {r.threshold}</div>
                      </div>
                      <Badge text={r.severity} tone="amber" />
                    </div>
                  ))}
                </div>
              </div>
              <div className="card">
                <h3 className="font-semibold text-sm mb-3">Triggered Alert History</h3>
                <div className="space-y-2">
                  {(alertsData.alerts || []).map((a: any) => (
                    <div key={a.id} className="bg-slate-950 p-3 rounded-lg border border-slate-800 text-xs">
                      <div className="flex justify-between font-medium text-white"><span>{a.title}</span><Badge text={a.severity} tone="red" /></div>
                      <div className="text-slate-400 mt-1">{a.message}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* AUDIT LOGS */}
          {tab === 'audit' && (
            <div className="space-y-4">
              <div className="card flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="font-semibold text-sm">Tamper-Evident Hash-Linked Audit Log</h3>
                  <p className="text-xs text-slate-400">Each record stores a SHA-256 hash chained to the previous event.</p>
                </div>
                <button onClick={verifyAudit} className="btn-primary flex items-center gap-1.5">
                  <ShieldCheck className="w-4 h-4" /> Verify Hash Chain
                </button>
              </div>
              {auditVerify && (
                <div className={`card border ${auditVerify.valid ? 'border-emerald-500/40 bg-emerald-500/10' : 'border-rose-500/40 bg-rose-500/10'}`}>
                  <div className="flex items-center gap-2 font-semibold text-sm">
                    {auditVerify.valid ? <CheckCircle2 className="w-4 h-4 text-emerald-400" /> : <XCircle className="w-4 h-4 text-rose-400" />}
                    {auditVerify.reason} ({auditVerify.checked_count} records checked)
                  </div>
                </div>
              )}
              <div className="card overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr><th className="py-2">#</th><th>Action</th><th>Actor</th><th>Entity</th><th>Hash (prefix)</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {auditLogs.map((e) => (
                      <tr key={e.id}>
                        <td className="py-2 font-mono">{e.sequence_num}</td>
                        <td className="font-mono text-indigo-300">{e.action}</td>
                        <td>{e.actor_email}</td>
                        <td>{e.entity_type}</td>
                        <td className="font-mono text-slate-500">{e.current_hash.slice(0, 16)}…</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* SETTINGS */}
          {tab === 'settings' && (
            <div className="card space-y-3 max-w-2xl">
              <h3 className="font-semibold text-sm">Workspace & Security Information</h3>
              <div className="text-xs text-slate-300 space-y-1">
                <div><strong>Organization:</strong> {auth.organization?.name}</div>
                <div><strong>Role:</strong> {auth.organization?.role}</div>
                <div><strong>User:</strong> {auth.user?.email}</div>
              </div>
              <p className="text-xs text-slate-400 border-t border-slate-800 pt-3">
                All provider API keys are intentionally excluded from dashboard storage. Configure database
                credentials (PostgreSQL recommended for production) and secrets using environment variables in
                <code className="text-indigo-300"> backend/.env</code>.
              </p>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
