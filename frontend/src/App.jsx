import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity, AlertCircle, AlertTriangle, ArrowDown, ArrowDownRight, ArrowRight,
  ArrowUpRight, BookOpen, Box, Check, CheckCircle2, ChevronDown, ChevronRight,
  CircleHelp, Clock3, Code2, Command, ExternalLink, FileCode2, FileText,
  Fingerprint, GitBranch, Github, Layers3, LayoutDashboard, LoaderCircle,
  Menu, MoreHorizontal, Package, Plus, RefreshCw, Search, Settings2, Shield,
  ShieldAlert, ShieldCheck, Sparkles, Upload, X, Zap,
} from 'lucide-react'
import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip,
} from 'recharts'

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api'
const navItems = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, group: 'WORKSPACE' },
  { id: 'analysis', label: 'Release analysis', icon: ShieldAlert, group: 'WORKSPACE' },
  { id: 'manifests', label: 'Manifest explorer', icon: FileCode2, group: 'WORKSPACE' },
  { id: 'projects', label: 'Projects', icon: Layers3, group: 'MANAGE' },
]

async function api(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, options)
  const contentType = response.headers.get('content-type') || ''
  const body = contentType.includes('application/json') ? await response.json() : await response.text()
  if (!response.ok) {
    const detail = typeof body === 'object' ? body?.detail : body
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${response.status})`)
  }
  return body
}

const fmt = value => new Intl.NumberFormat('en-US').format(value || 0)
const pretty = value => (value || '').replaceAll('_', ' ')
const dateLabel = value => value ? new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '—'

function IconButton({ children, label, onClick, className = '' }) {
  return <button className={`icon-button ${className}`} aria-label={label} title={label} onClick={onClick}>{children}</button>
}

function RiskPill({ risk }) {
  const key = (risk || 'unknown').toLowerCase()
  return <span className={`risk-pill ${key}`}><i />{key}</span>
}

function StatusPill({ status }) {
  const good = ['completed', 'ok', 'connected', 'resolved'].includes(status)
  return <span className={`status-pill ${good ? 'good' : 'muted'}`}><i />{pretty(status || 'unknown')}</span>
}

function MetricCard({ label, value, detail, icon: Icon, trend, tone = '' }) {
  return <article className="metric-card">
    <div className="metric-top"><span>{label}</span><span className={`metric-icon ${tone}`}><Icon size={17}/></span></div>
    <div className="metric-value">{value}</div>
    <div className="metric-foot"><span>{detail}</span>{trend && <span className="metric-trend"><ArrowUpRight size={13}/>{trend}</span>}</div>
  </article>
}

function SectionHeading({ eyebrow, title, description, action }) {
  return <div className="section-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1>{description && <p>{description}</p>}</div>{action}</div>
}

function EmptyState({ icon: Icon = Package, title, text, action }) {
  return <div className="empty-state"><div className="empty-icon"><Icon size={22}/></div><h3>{title}</h3><p>{text}</p>{action}</div>
}

function App() {
  const [page, setPage] = useState('overview')
  const [mobileNav, setMobileNav] = useState(false)
  const [projects, setProjects] = useState([])
  const [apiStatus, setApiStatus] = useState('checking')
  const [dbStatus, setDbStatus] = useState('checking')
  const [loadingProjects, setLoadingProjects] = useState(true)
  const [toast, setToast] = useState('')
  const [analyses, setAnalyses] = useState(() => {
    try { return JSON.parse(localStorage.getItem('dbg-analyses') || '[]') } catch { return [] }
  })
  const [manifest, setManifest] = useState(null)
  const [analysisResult, setAnalysisResult] = useState(null)
  const [selectedEvidence, setSelectedEvidence] = useState(null)
  const [searchTerm, setSearchTerm] = useState('')
  const [showProjectModal, setShowProjectModal] = useState(false)
  const [projectForm, setProjectForm] = useState({ name: '', ecosystem: 'python', repository_url: '' })
  const [projectSaving, setProjectSaving] = useState(false)
  const [analysisForm, setAnalysisForm] = useState({ package_name: 'httpx', current_version: '0.27.0', target_version: '0.28.0', python_version: '3.11', platform_python_implementation: 'CPython', implementation_name: 'cpython', os_name: 'nt', sys_platform: 'win32', platform_system: 'Windows', platform_machine: 'AMD64' })
  const [analyzing, setAnalyzing] = useState(false)
  const [parsing, setParsing] = useState(false)
  const [file, setFile] = useState(null)
  const [activeProject, setActiveProject] = useState('all')
  const fileInput = useRef(null)

  const notify = useCallback(message => {
    setToast(message)
    window.clearTimeout(notify.timer)
    notify.timer = window.setTimeout(() => setToast(''), 3600)
  }, [])

  const refresh = useCallback(async () => {
    setLoadingProjects(true)
    try {
      const data = await api('/projects')
      setProjects(data)
      setApiStatus('connected')
    } catch (error) {
      setApiStatus('offline')
      notify(`API unavailable: ${error.message}`)
    } finally { setLoadingProjects(false) }
    try {
      await api('/health/db')
      setDbStatus('connected')
    } catch { setDbStatus('offline') }
  }, [notify])

  useEffect(() => { refresh() }, [refresh])
  useEffect(() => { localStorage.setItem('dbg-analyses', JSON.stringify(analyses.slice(0, 12))) }, [analyses])

  const findingsCount = analyses.reduce((sum, item) => sum + (item.finding_count || 0), 0)
  const highCount = analyses.filter(item => item.overall_risk === 'high').length
  const chartData = useMemo(() => {
    const days = Array.from({ length: 7 }, (_, index) => {
      const date = new Date(); date.setDate(date.getDate() - (6 - index))
      const key = date.toLocaleDateString(undefined, { weekday: 'short' })
      const count = analyses.filter(item => new Date(item.createdAt).toDateString() === date.toDateString()).length
      return { day: key, scans: count }
    })
    return days
  }, [analyses])

  async function createProject(event) {
    event.preventDefault(); setProjectSaving(true)
    try {
      const created = await api('/projects', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(projectForm) })
      setProjects(prev => [...prev, created]); setShowProjectModal(false)
      setProjectForm({ name: '', ecosystem: 'python', repository_url: '' }); notify('Project created successfully.')
    } catch (error) { notify(error.message) } finally { setProjectSaving(false) }
  }

  async function parseManifest() {
    if (!file) return
    setParsing(true)
    const data = new FormData(); data.append('file', file)
    try {
      const parsed = await api('/manifests/parse', { method: 'POST', body: data })
      setManifest(parsed); setPage('manifests'); notify(`${parsed.dependency_count} dependencies parsed from ${parsed.filename}.`)
    } catch (error) { notify(error.message) } finally { setParsing(false) }
  }

  async function saveManifestToProject(projectId) {
    if (!file || !projectId) return
    const data = new FormData(); data.append('file', file)
    try {
      const saved = await api(`/projects/${projectId}/manifests`, { method: 'POST', body: data })
      notify(`${saved.filename} saved to project.`); await refresh()
    } catch (error) { notify(error.message) }
  }

  async function runAnalysis(event) {
    event.preventDefault(); setAnalyzing(true); setAnalysisResult(null)
    const payload = {
      package_name: analysisForm.package_name.trim(), current_version: analysisForm.current_version.trim(),
      target_version: analysisForm.target_version.trim(), python_version: analysisForm.python_version.trim(),
      environment: {
        platform_python_implementation: analysisForm.platform_python_implementation,
        implementation_name: analysisForm.implementation_name, os_name: analysisForm.os_name,
        sys_platform: analysisForm.sys_platform, platform_system: analysisForm.platform_system,
        platform_machine: analysisForm.platform_machine,
      },
    }
    try {
      const result = await api('/releases/analyze-breakage', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
      setAnalysisResult(result); setSelectedEvidence(null)
      const saved = { ...result, createdAt: new Date().toISOString() }
      setAnalyses(prev => [saved, ...prev].slice(0, 12)); notify('Release analysis completed.')
    } catch (error) { notify(error.message) } finally { setAnalyzing(false) }
  }

  const openAnalysis = item => { setAnalysisResult(item); setPage('analysis'); setSelectedEvidence(null) }
  const filteredProjects = projects.filter(project => `${project.name} ${project.ecosystem}`.toLowerCase().includes(searchTerm.toLowerCase()))

  return <div className="app-shell">
    <aside className={`sidebar ${mobileNav ? 'open' : ''}`}>
      <div className="brand"><div className="brand-mark"><Shield size={19}/><span /></div><div className="brand-copy"><strong>DBG<span>.</span></strong><small>DEPENDENCY INTELLIGENCE</small></div><IconButton label="Close navigation" className="mobile-close" onClick={() => setMobileNav(false)}><X size={18}/></IconButton></div>
      <div className="workspace-switch"><div className="workspace-avatar">D</div><div><strong>Engineering workspace</strong><small>Personal workspace</small></div><ChevronDown size={14}/></div>
      <nav className="side-nav">
        {['WORKSPACE', 'MANAGE'].map(group => <div className="nav-group" key={group}><div className="nav-label">{group}</div>{navItems.filter(item => item.group === group).map(item => <button key={item.id} className={`nav-item ${page === item.id ? 'active' : ''}`} onClick={() => { setPage(item.id); setMobileNav(false) }}><item.icon size={17}/><span>{item.label}</span>{item.id === 'analysis' && analyses.length > 0 && <em>{analyses.length}</em>}</button>)}</div>)}
      </nav>
      <div className="sidebar-bottom"><div className="plan-card"><div className="plan-top"><span>LOCAL INSTANCE</span><span className="live-dot"/></div><div className="plan-title">Your analysis workspace</div><div className="plan-meta">API and database connectivity</div><div className="connection-row"><span>API</span><StatusPill status={apiStatus}/></div><div className="connection-row"><span>Database</span><StatusPill status={dbStatus}/></div></div><button className="nav-item muted-nav" onClick={() => refresh()}><RefreshCw size={16}/>Refresh connection</button><div className="user-row"><div className="user-avatar">AD</div><div><strong>Developer</strong><small>AI / Backend Engineer</small></div><MoreHorizontal size={18}/></div></div>
    </aside>
    {mobileNav && <button className="mobile-scrim" onClick={() => setMobileNav(false)} aria-label="Close menu"/>}

    <main className="main-area">
      <header className="topbar"><div className="topbar-left"><IconButton label="Open navigation" className="mobile-menu" onClick={() => setMobileNav(true)}><Menu size={19}/></IconButton><div className="breadcrumbs"><span>Workspace</span><ChevronRight size={13}/><strong>{navItems.find(item => item.id === page)?.label || 'Overview'}</strong></div></div><div className="topbar-right"><div className="system-status"><span className="live-dot"/> SYSTEM {apiStatus === 'connected' ? 'OPERATIONAL' : apiStatus === 'offline' ? 'OFFLINE' : 'CHECKING'}</div><IconButton label="Search" onClick={() => document.getElementById('global-search')?.focus()}><Search size={17}/></IconButton><IconButton label="Help"><CircleHelp size={17}/></IconButton><div className="top-avatar">AD</div></div></header>
      <div className="content-wrap">
        {page === 'overview' && <>
          <SectionHeading eyebrow="SYSTEM OVERVIEW / 01" title="Dependency intelligence" description="A clear view of release health, dependency changes and evidence-backed risk." action={<button className="button button-primary" onClick={() => setPage('analysis')}><Plus size={16}/> New analysis</button>}/>
          <div className="hero-strip"><div className="hero-copy"><div className="hero-kicker"><span className="live-dot"/> ENGINE STATUS</div><h2>Know what changes<br/>before you upgrade.</h2><p>Trace dependency shifts, inspect release evidence, and understand the impact before it reaches production.</p><button className="text-button" onClick={() => setPage('analysis')}>Run a release analysis <ArrowRight size={15}/></button></div><div className="hero-graphic"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="orbit orbit-three"/><div className="orbit-core"><ShieldCheck size={31}/></div><div className="orbit-node node-a"><Package size={16}/></div><div className="orbit-node node-b"><GitBranch size={16}/></div><div className="orbit-node node-c"><Fingerprint size={16}/></div><div className="graphic-label label-a">DEPENDENCIES</div><div className="graphic-label label-b">RELEASE SIGNALS</div></div><div className="hero-index">DBG / 2026</div></div>
          <div className="metrics-grid"><MetricCard label="Projects tracked" value={fmt(projects.length)} detail="Registered workspaces" icon={Layers3}/><MetricCard label="Analyses run" value={fmt(analyses.length)} detail="This browser session" icon={Activity} tone="orange"/><MetricCard label="Findings detected" value={fmt(findingsCount)} detail="Across saved analyses" icon={AlertTriangle} tone="red"/><MetricCard label="High-risk upgrades" value={fmt(highCount)} detail="Deterministic assessment" icon={ShieldAlert} tone="green"/></div>
          <div className="dashboard-grid"><section className="panel activity-panel"><div className="panel-heading"><div><div className="eyebrow">ACTIVITY</div><h3>Analysis activity</h3></div><span className="panel-note">LAST 7 DAYS</span></div><div className="chart-summary"><strong>{fmt(analyses.length)}</strong><span>saved analyses</span></div><div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chartData} margin={{ top: 10, right: 4, left: -22, bottom: 0 }}><defs><linearGradient id="scanFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#e58b4b" stopOpacity={0.24}/><stop offset="95%" stopColor="#e58b4b" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="#292d2f" vertical={false}/><Tooltip contentStyle={{ background: '#1b1f20', border: '1px solid #343a3c', borderRadius: 8, color: '#f2f1eb', fontSize: 12 }} labelStyle={{ color: '#a4aaa8' }}/><Area type="monotone" dataKey="scans" stroke="#e58b4b" strokeWidth={2} fill="url(#scanFill)"/></AreaChart></ResponsiveContainer></div><div className="chart-days">{chartData.map(d => <span key={d.day}>{d.day}</span>)}</div></section>
            <section className="panel quick-panel"><div className="panel-heading"><div><div className="eyebrow">QUICK ACTIONS</div><h3>Start with a signal</h3></div><Zap size={17} className="subtle-icon"/></div><button className="quick-action" onClick={() => setPage('analysis')}><div className="quick-icon orange-bg"><ShieldAlert size={17}/></div><div><strong>Analyze a release</strong><small>Compare package versions for breakage</small></div><ArrowUpRight size={16}/></button><button className="quick-action" onClick={() => { setPage('manifests'); fileInput.current?.click() }}><div className="quick-icon"><Upload size={17}/></div><div><strong>Inspect a manifest</strong><small>Parse requirements or project dependencies</small></div><ArrowUpRight size={16}/></button><button className="quick-action" onClick={() => setShowProjectModal(true)}><div className="quick-icon"><Plus size={17}/></div><div><strong>Create a project</strong><small>Organize a repository workspace</small></div><ArrowUpRight size={16}/></button></section></div>
          <section className="panel table-panel"><div className="panel-heading"><div><div className="eyebrow">RECENT RUNS</div><h3>Latest release analyses</h3></div><button className="button button-quiet" onClick={() => setPage('analysis')}>Open analysis <ArrowRight size={14}/></button></div>{analyses.length ? <AnalysisTable items={analyses.slice(0, 5)} onOpen={openAnalysis}/> : <EmptyState icon={Activity} title="No analyses yet" text="Your completed release checks will appear here." action={<button className="button button-secondary" onClick={() => setPage('analysis')}>Run first analysis <ArrowRight size={14}/></button>}/>}</section>
          <input ref={fileInput} type="file" accept="requirements.txt,.txt,pyproject.toml,.toml,package.json,.json" hidden onChange={event => { setFile(event.target.files?.[0] || null); setPage('manifests') }}/>
        </>}

        {page === 'analysis' && <>
          <SectionHeading eyebrow="RELEASE INTELLIGENCE / 02" title="Release analysis" description="Compare two package releases and inspect deterministic findings alongside retrieved evidence." action={<span className="api-tag"><span className="live-dot"/> LIVE API</span>}/>
          <div className="analysis-layout"><section className="panel analysis-form-panel"><div className="panel-heading"><div><div className="eyebrow">ANALYSIS INPUT</div><h3>Configure release comparison</h3></div><span className="step-index">01 / 02</span></div><form onSubmit={runAnalysis} className="analysis-form"><label>Package name<input required value={analysisForm.package_name} onChange={e => setAnalysisForm({ ...analysisForm, package_name: e.target.value })} placeholder="e.g. httpx"/></label><div className="form-two"><label>Current version<input required value={analysisForm.current_version} onChange={e => setAnalysisForm({ ...analysisForm, current_version: e.target.value })} placeholder="0.27.0"/></label><label>Target version<input required value={analysisForm.target_version} onChange={e => setAnalysisForm({ ...analysisForm, target_version: e.target.value })} placeholder="0.28.0"/></label></div><div className="form-divider"><span>Target environment</span><i/></div><label>Python version<input required value={analysisForm.python_version} onChange={e => setAnalysisForm({ ...analysisForm, python_version: e.target.value })} placeholder="3.11"/></label><details className="environment-details"><summary><Settings2 size={14}/> Advanced environment markers <ChevronDown size={14}/></summary><div className="form-two"><label>Platform system<input value={analysisForm.platform_system} onChange={e => setAnalysisForm({ ...analysisForm, platform_system: e.target.value })}/></label><label>System platform<input value={analysisForm.sys_platform} onChange={e => setAnalysisForm({ ...analysisForm, sys_platform: e.target.value })}/></label><label>OS name<input value={analysisForm.os_name} onChange={e => setAnalysisForm({ ...analysisForm, os_name: e.target.value })}/></label><label>Machine<input value={analysisForm.platform_machine} onChange={e => setAnalysisForm({ ...analysisForm, platform_machine: e.target.value })}/></label><label>Implementation<input value={analysisForm.platform_python_implementation} onChange={e => setAnalysisForm({ ...analysisForm, platform_python_implementation: e.target.value })}/></label><label>Implementation name<input value={analysisForm.implementation_name} onChange={e => setAnalysisForm({ ...analysisForm, implementation_name: e.target.value })}/></label></div></details><button className="button button-primary button-wide" disabled={analyzing}>{analyzing ? <><LoaderCircle className="spin" size={16}/> Analyzing releases…</> : <><ShieldCheck size={16}/> Run breakage analysis <ArrowRight size={15}/></>}</button><p className="form-footnote"><ShieldCheck size={13}/> Deterministic analysis runs first. RAG and AI are added when findings exist.</p></form></section>
            <div className="analysis-side"><section className="panel process-panel"><div className="eyebrow">ANALYSIS PIPELINE</div><h3>From metadata to evidence</h3><div className="pipeline"><div className="pipeline-item"><span className="pipeline-icon"><Package size={16}/></span><div><strong>Release metadata</strong><small>PyPI package requirements</small></div><StatusPill status="ready"/></div><div className="pipeline-line"/><div className="pipeline-item"><span className="pipeline-icon orange-line"><GitBranch size={16}/></span><div><strong>Breakage detector</strong><small>Version and dependency diff</small></div><StatusPill status="ready"/></div><div className="pipeline-line"/><div className="pipeline-item"><span className="pipeline-icon"><BookOpen size={16}/></span><div><strong>Evidence retrieval</strong><small>Release notes in pgvector</small></div><StatusPill status="ready"/></div><div className="pipeline-line"/><div className="pipeline-item"><span className="pipeline-icon"><Sparkles size={16}/></span><div><strong>AI interpretation</strong><small>Groq grounded explanation</small></div><StatusPill status="ready"/></div></div></section><div className="note-card"><div className="note-icon"><AlertCircle size={17}/></div><div><strong>Risk assessments stay separate</strong><p>Deterministic risk reports detected dependency changes. AI risk estimates likely impact from available evidence. Neither silently replaces the other.</p></div></div></div></div>
          {analyzing && <div className="panel analyzing-panel"><LoaderCircle className="spin" size={20}/><div><strong>Inspecting {analysisForm.package_name} releases</strong><p>Fetching metadata, comparing dependencies and retrieving supporting release evidence.</p></div></div>}
          {analysisResult && <AnalysisDetail result={analysisResult} selectedEvidence={selectedEvidence} setSelectedEvidence={setSelectedEvidence}/>}
          {!analysisResult && !analyzing && <div className="analysis-placeholder"><div className="placeholder-mark"><ShieldCheck size={26}/></div><div><strong>Ready when you are</strong><p>Configure a package and version range to generate a release intelligence report.</p></div><span>AWAITING INPUT</span></div>}
        </>}

        {page === 'manifests' && <>
          <SectionHeading eyebrow="DEPENDENCY INVENTORY / 03" title="Manifest explorer" description="Parse supported manifests into a structured dependency inventory." action={<button className="button button-secondary" onClick={() => fileInput.current?.click()}><Upload size={15}/> Choose file</button>}/>
          <div className="manifest-drop panel" onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); const dropped = e.dataTransfer.files?.[0]; if (dropped) setFile(dropped) }}><input ref={fileInput} type="file" accept="requirements.txt,.txt,pyproject.toml,.toml,package.json,.json" hidden onChange={e => setFile(e.target.files?.[0] || null)}/><div className="upload-icon"><Upload size={22}/></div><h3>{file ? file.name : 'Drop a dependency manifest here'}</h3><p>Supports requirements.txt, pyproject.toml and package.json · Max 1 MB</p><div className="upload-actions"><button className="button button-secondary" onClick={() => fileInput.current?.click()}>Browse files</button><button className="button button-primary" disabled={!file || parsing} onClick={parseManifest}>{parsing ? <LoaderCircle className="spin" size={15}/> : <FileCode2 size={15}/>} Parse manifest</button></div></div>
          {manifest && <><div className="manifest-summary"><div><span>MANIFEST</span><strong>{manifest.filename}</strong></div><div><span>DEPENDENCIES</span><strong>{fmt(manifest.dependency_count)}</strong></div><div><span>STATUS</span><strong className="success-text"><CheckCircle2 size={15}/> Parsed</strong></div><div className="save-project"><select defaultValue="" onChange={e => e.target.value && saveManifestToProject(e.target.value)}><option value="">Save to project…</option>{projects.map(p => <option value={p.id} key={p.id}>{p.name}</option>)}</select></div></div><section className="panel table-panel"><div className="panel-heading"><div><div className="eyebrow">PARSED OUTPUT</div><h3>Dependency inventory</h3></div><span className="panel-note">{manifest.dependencies?.length || 0} RECORDS</span></div><DependencyTable dependencies={manifest.dependencies || []}/></section></>}
          {!manifest && <div className="manifest-info-grid"><div className="info-tile"><FileText size={18}/><strong>requirements.txt</strong><span>PEP 508 dependency declarations</span></div><div className="info-tile"><Code2 size={18}/><strong>pyproject.toml</strong><span>Project and optional dependencies</span></div><div className="info-tile"><Box size={18}/><strong>package.json</strong><span>JavaScript package dependencies</span></div></div>}
        </>}

        {page === 'projects' && <>
          <SectionHeading eyebrow="WORKSPACE MANAGEMENT / 04" title="Projects" description="Organize dependency manifests and repository context in one place." action={<button className="button button-primary" onClick={() => setShowProjectModal(true)}><Plus size={16}/> New project</button>}/>
          <div className="project-toolbar"><div className="search-field"><Search size={16}/><input id="global-search" placeholder="Search projects…" value={searchTerm} onChange={e => setSearchTerm(e.target.value)}/></div><span>{projects.length} PROJECTS</span></div>
          {loadingProjects ? <div className="loading-row"><LoaderCircle className="spin"/> Loading projects…</div> : filteredProjects.length ? <div className="projects-grid">{filteredProjects.map(project => <article className="project-card panel" key={project.id}><div className="project-card-top"><div className="project-icon"><Github size={19}/></div><button className="icon-button"><MoreHorizontal size={17}/></button></div><h3>{project.name}</h3><p>{project.repository_url || 'No repository URL connected'}</p><div className="project-card-bottom"><span className="ecosystem-tag">{project.ecosystem}</span><span>Created {dateLabel(project.created_at)}</span></div><div className="project-card-action"><button className="text-button" onClick={() => { setActiveProject(String(project.id)); setPage('manifests') }}>Manage manifests <ArrowRight size={14}/></button></div></article>)}</div> : <div className="panel"><EmptyState icon={Layers3} title="No projects found" text={searchTerm ? 'Try a different search term.' : 'Create a project to organize your dependency manifests.'} action={<button className="button button-primary" onClick={() => setShowProjectModal(true)}><Plus size={15}/> Create project</button>}/></div>}
        </>}
      </div>
      <footer className="app-footer"><span>DBG <b>·</b> DEPENDENCY BREAKAGE GUARDIAN</span><span>ENGINEERING BUILD <b>0.1.0</b></span><span>DETERMINISTIC FIRST. EVIDENCE ALWAYS.</span></footer>
    </main>

    {showProjectModal && <div className="modal-backdrop" onMouseDown={e => e.target === e.currentTarget && setShowProjectModal(false)}><form className="modal panel" onSubmit={createProject}><div className="modal-heading"><div><div className="eyebrow">NEW WORKSPACE</div><h3>Create project</h3></div><IconButton label="Close" onClick={() => setShowProjectModal(false)}><X size={18}/></IconButton></div><label>Project name<input required maxLength={200} value={projectForm.name} onChange={e => setProjectForm({ ...projectForm, name: e.target.value })} placeholder="e.g. Payments API"/></label><label>Ecosystem<select value={projectForm.ecosystem} onChange={e => setProjectForm({ ...projectForm, ecosystem: e.target.value })}><option value="python">Python</option><option value="javascript">JavaScript</option><option value="typescript">TypeScript</option><option value="mixed">Mixed</option></select></label><label>Repository URL <span className="optional">OPTIONAL</span><input value={projectForm.repository_url} onChange={e => setProjectForm({ ...projectForm, repository_url: e.target.value })} placeholder="https://github.com/org/repo"/></label><div className="modal-actions"><button type="button" className="button button-quiet" onClick={() => setShowProjectModal(false)}>Cancel</button><button className="button button-primary" disabled={projectSaving}>{projectSaving ? <LoaderCircle className="spin" size={15}/> : <Plus size={15}/>} Create project</button></div></form></div>}
    {toast && <div className="toast"><CheckCircle2 size={16}/>{toast}<button onClick={() => setToast('')}><X size={14}/></button></div>}
  </div>
}

function AnalysisTable({ items, onOpen }) {
  return <div className="table-scroll"><table><thead><tr><th>PACKAGE</th><th>VERSION RANGE</th><th>FINDINGS</th><th>RISK</th><th>AI / RAG</th><th>DATE</th><th/></tr></thead><tbody>{items.map((item, index) => <tr key={`${item.package}-${item.createdAt || index}`} onClick={() => onOpen(item)}><td><div className="package-cell"><span className="package-avatar"><Package size={15}/></span><strong>{item.package || item.package_name}</strong></div></td><td><span className="mono">{item.current_version} <ArrowRight size={12}/> {item.target_version}</span></td><td>{item.finding_count ?? item.findings?.length ?? 0} signals</td><td><RiskPill risk={item.overall_risk}/></td><td><span className="mini-status">{item.ai_status === 'completed' ? 'AI ready' : pretty(item.ai_status || '—')}</span></td><td>{dateLabel(item.createdAt)}</td><td><ChevronRight size={15} className="row-arrow"/></td></tr>)}</tbody></table></div>
}

function DependencyTable({ dependencies }) {
  if (!dependencies.length) return <EmptyState title="No dependencies found" text="The parser did not return any dependency declarations."/>
  return <div className="table-scroll"><table><thead><tr><th>PACKAGE</th><th>REQUESTED SPECIFIER</th><th>GROUP</th><th>EXTRAS</th><th>MARKER</th></tr></thead><tbody>{dependencies.map((dep, index) => <tr key={`${dep.name}-${index}`}><td><strong>{dep.name}</strong></td><td><code>{dep.requested_specifier || '—'}</code></td><td><span className="ecosystem-tag">{dep.group || dep.dependency_group || 'main'}</span></td><td>{dep.extras?.length ? dep.extras.join(', ') : '—'}</td><td className="marker-cell">{dep.marker || '—'}</td></tr>)}</tbody></table></div>
}

function AnalysisDetail({ result, selectedEvidence, setSelectedEvidence }) {
  const findings = result.findings || []
  const evidence = result.evidence || []
  const assessment = result.evidence_assessment || []
  const ai = result.ai_explanation
  const assessmentFor = doc => assessment.find(item => item.version === doc.version && item.source_url === doc.source_url)
  const classification = (doc, finding) => assessmentFor(doc)?.support_by_finding?.find(item => item.finding_type === finding.finding_type && item.affected_package === finding.package)?.classification || 'unclassified'
  return <section className="results-section"><div className="results-heading"><div><div className="eyebrow">ANALYSIS OUTPUT / REPORT</div><h2>Release intelligence report</h2><p>{result.package || result.package_name} · {result.current_version} → {result.target_version}</p></div><div className="result-status"><StatusPill status={result.rag_status}/><StatusPill status={result.ai_status}/></div></div>
    <div className="result-metrics"><div className="result-metric"><span>DETERMINISTIC RISK</span><RiskPill risk={result.overall_risk}/></div><div className="result-metric"><span>AI-ASSESSED RISK</span><RiskPill risk={ai?.risk_level || 'unavailable'}/></div><div className="result-metric"><span>FINDINGS</span><strong>{findings.length}</strong></div><div className="result-metric"><span>RETRIEVED EVIDENCE</span><strong>{result.evidence_count ?? evidence.length}</strong></div></div>
    <div className="results-grid"><section className="panel findings-panel"><div className="panel-heading"><div><div className="eyebrow">DETERMINISTIC ENGINE</div><h3>Detected signals</h3></div><span className="panel-note">{findings.length} FINDINGS</span></div>{findings.length ? findings.map((finding, index) => <div className="finding-item" key={index}><div className="finding-icon"><AlertTriangle size={17}/></div><div className="finding-body"><div className="finding-top"><strong>{pretty(finding.finding_type)}</strong><RiskPill risk={finding.risk}/></div><p>{finding.description}</p><div className="finding-meta"><span>AFFECTED PACKAGE</span><code>{finding.package || result.package}</code></div></div></div>) : <EmptyState icon={ShieldCheck} title="No breakage signals detected" text="The deterministic engine did not identify dependency changes in this release range."/>}</section>
      <section className="panel ai-panel"><div className="panel-heading"><div><div className="eyebrow">GROQ / GROUNDED INTERPRETATION</div><h3>AI assessment</h3></div><Sparkles size={17} className="subtle-icon"/></div>{ai ? <><RiskPill risk={ai.risk_level}/><p className="ai-summary">{ai.summary}</p>{ai.explanations?.map((item, index) => <div className="ai-explanation" key={index}><strong>{pretty(item.finding_type)}</strong><p>{item.explanation}</p></div>)}{ai.recommendations?.length > 0 && <div className="recommendations"><div className="eyebrow">RECOMMENDED NEXT STEPS</div>{ai.recommendations.map((item, index) => <div className="recommendation" key={index}><span>{String(index + 1).padStart(2, '0')}</span><p>{item}</p></div>)}</div>}</> : result.ai_status === 'skipped_no_findings' ? <EmptyState icon={ShieldCheck} title="AI analysis skipped" text="No deterministic breakage signals were found, so retrieval and AI explanation were not run."/> : <EmptyState icon={Sparkles} title="AI explanation unavailable" text="The deterministic findings are still available. Check the backend logs or API connectivity."/>}</section></div>
    <section className="panel evidence-panel"><div className="panel-heading"><div><div className="eyebrow">RETRIEVAL / PROVENANCE</div><h3>Evidence explorer</h3><p>Retrieved release documents and how strongly they support each finding.</p></div><span className="panel-note">{evidence.length} DOCUMENTS</span></div>{evidence.length ? <div className="evidence-list">{evidence.map((doc, index) => { const support = findings[0] ? classification(doc, findings[0]) : 'related_context'; return <button className={`evidence-row ${selectedEvidence === index ? 'selected' : ''}`} key={`${doc.source_url}-${index}`} onClick={() => setSelectedEvidence(selectedEvidence === index ? null : index)}><div className="evidence-index">0{index + 1}</div><div className="evidence-main"><div className="evidence-title"><strong>{result.package || result.package_name} <span>v{doc.version}</span></strong><span className={`classification ${support}`}>{pretty(support)}</span></div><p>{doc.content?.slice(0, 180)}{doc.content?.length > 180 ? '…' : ''}</p><div className="evidence-url"><ExternalLink size={12}/>{doc.source_url}</div>{selectedEvidence === index && <div className="evidence-expanded"><pre>{doc.content}</pre><div className="evidence-bottom"><span>SIMILARITY SCORE <b>{Number(doc.similarity || 0).toFixed(4)}</b></span><a href={doc.source_url} target="_blank" rel="noreferrer" onClick={e => e.stopPropagation()}>Open source <ExternalLink size={12}/></a></div></div>}</div><ChevronDown size={16} className={`evidence-chevron ${selectedEvidence === index ? 'rotated' : ''}`}/></button>})}</div> : <EmptyState icon={BookOpen} title="No supporting documents retrieved" text="RAG did not return relevant release evidence for this analysis."/>}</section>
    <div className="risk-disclaimer"><ShieldCheck size={15}/><p><strong>Two independent assessments.</strong> Deterministic risk reflects detected dependency changes. AI-assessed risk reflects the model's interpretation of retrieved evidence. Related context is not proof of a breaking change.</p></div>
  </section>
}

export default App
