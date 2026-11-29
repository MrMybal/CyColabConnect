import { Activity, ArrowUpCircle, Bot, FolderOpen, Loader2, LogOut, PanelRightClose, PanelRightOpen, Settings, Upload } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api, sendFiles, type AppEvent, type AuthStatus, type Info, type Notebook, type NotebookSummary, type Runtime, type Transfer, type UpdateStatus, type UploadRequest, type Usage } from './api'
import { AppSettingsDialog } from './components/AppSettingsDialog'
import { Login } from './components/Login'
import { NotebookView } from './components/NotebookView'
import { FilesPanel, McpPanel } from './components/SidePanels'
import { Sidebar } from './components/Sidebar'
import { useEvents, useEventsConnected } from './events'
import { ResourcesPanel as ResourceMonitor, LogsPanel, McpSessions } from './components/ObservabilityPanels'
import { TransferCenter } from './components/TransferCenter'
import { DriveConsent } from './components/DriveConsent'
import { useUploadQueue } from './transfers'
import { contextualHelp } from './help'

type Toast = { id: number; message: string; kind: 'error' | 'info' }
type Tab = 'files' | 'resources' | 'mcp' | 'logs' | 'transfers'

const storage = {
  get: (k: string) => {
    try {
      return localStorage.getItem(k)
    } catch {
      return null
    }
  },
  set: (k: string, v: string | null) => {
    try {
      if (v === null) localStorage.removeItem(k)
      else localStorage.setItem(k, v)
    } catch {
      /* ignore */
    }
  },
}

function usePrefersDark() {
  const q = '(prefers-color-scheme: dark)'
  const [dark, setDark] = useState(() => matchMedia(q).matches)
  useEffect(() => {
    const m = matchMedia(q)
    const on = () => setDark(m.matches)
    m.addEventListener('change', on)
    return () => m.removeEventListener('change', on)
  }, [])
  return dark
}

export default function App() {
  const dark = usePrefersDark()
  const connected = useEventsConnected()
  const [auth, setAuth] = useState<AuthStatus | null>(null)
  const [info, setInfo] = useState<Info | null>(null)
  const [notebooks, setNotebooks] = useState<NotebookSummary[]>([])
  const [runtimes, setRuntimes] = useState<Runtime[]>([])
  const [usage, setUsage] = useState<Usage | null>(null)
  const [selected, setSelected] = useState<string | null>(() => storage.get('cc.notebook'))
  const [current, setCurrent] = useState<Notebook | null>(null)
  const [tab, setTab] = useState<Tab>(() => (storage.get('cc.tab') as Tab) || 'mcp')
  const [panelOpen, setPanelOpen] = useState(() => storage.get('cc.panel') !== '0')
  const [activity, setActivity] = useState<AppEvent[]>([])
  const [toasts, setToasts] = useState<Toast[]>([])
  const [drivePrompts,setDrivePrompts]=useState<any[]>([])
  const [selectedRuntime,setSelectedRuntime]=useState<string|null>(null)
  const [globalLogs,setGlobalLogs]=useState(false)
  const uploadQueue=useUploadQueue()
  const [transfers, setTransfers] = useState<Transfer[]>([])
  const [uploadRequests, setUploadRequests] = useState<UploadRequest[]>([])
  const [handlingUploads, setHandlingUploads] = useState<string[]>([])

  const [showSettings, setShowSettings] = useState(false)
  const [closing, setClosing] = useState(false)
  const [update, setUpdate] = useState<UpdateStatus | null>(null)
  const [, setTick] = useState(0)

  const documentationUrl = contextualHelp(Boolean(auth?.authenticated), showSettings, globalLogs, panelOpen ? tab : null, Boolean(selected))
  useEffect(() => {
    const openHelp = (event: KeyboardEvent) => {
      if (event.key !== 'F1' || event.ctrlKey || event.altKey || event.metaKey) return
      event.preventDefault()
      window.open(documentationUrl, '_blank', 'noopener,noreferrer')
    }
    window.addEventListener('keydown', openHelp)
    return () => window.removeEventListener('keydown', openHelp)
  }, [documentationUrl])

  const toast = useCallback((message: string, kind: Toast['kind'] = 'error') => {
    const id = Date.now() + Math.random()
    setToasts((t) => [...t.slice(-3), { id, message, kind }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 8000)
  }, [])

  const loadNotebooks = useCallback(() => api.notebooks().then(setNotebooks).catch((e) => toast(e.message)), [toast])
  const loadRuntimes = useCallback(
    (refresh = true) =>
      api
        .runtimes()
        .then(setRuntimes)
        .catch((e) => (refresh ? toast(e.message) : undefined)),
    [toast],
  )
  const loadUsage = useCallback(() => api.usage().then(setUsage).catch(() => {}), [])

  useEffect(() => {
    api.authStatus().then(setAuth)
    api.info().then(setInfo)
    api.activity().then(setActivity).catch(() => {})
    api.updateStatus().then(setUpdate).catch(() => {})
  }, [])

  const onUpdateOpened = () => {
    setShowSettings(false)
    toast('Fenêtre CyInstaller ouverte. Choisissez la mise à jour ou « Plus tard ». Après la relance, actualisez cette page.', 'info')
  }

  useEffect(() => {
    if (!auth?.authenticated) return
    loadNotebooks()
    loadRuntimes()
    loadUsage()
    const id = setInterval(loadUsage, 60_000)
    return () => clearInterval(id)
  }, [auth?.authenticated, loadNotebooks, loadRuntimes, loadUsage])

  // Re-render every 30 s so idle durations stay current.
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 30_000)
    return () => clearInterval(id)
  }, [])

  useEffect(() => storage.set('cc.notebook', selected), [selected])
  useEffect(() => storage.set('cc.tab', tab), [tab])
  useEffect(() => storage.set('cc.panel', panelOpen ? '1' : '0'), [panelOpen])

  useEffect(() => {
    if (!connected) return
    api.drivePrompts().then(setDrivePrompts).catch(()=>{})
    api.uploads().then((result) => {
      setTransfers(result.transfers)
      setUploadRequests(result.requests)
    }).catch((e) => toast(e.message))
  }, [connected, toast])

  const handleUploadRequest = async (prompt: UploadRequest, files?: File[]) => {
    if (files?.length === 0) return
    setHandlingUploads((current) => [...current, prompt.id])
    try {
      if (files) {
        if (prompt.notebook_id) setSelected(prompt.notebook_id)
        setTab('files')
        setPanelOpen(true)
      }
      const errors = files ? await sendFiles(prompt.endpoint, prompt.directory, files, prompt.id) : []
      await api.finishUploadRequest(prompt.id, !files, errors)
      for (const error of errors) toast(error)
    } catch (e) {
      toast((e as Error).message)
    } finally {
      setHandlingUploads((current) => current.filter((id) => id !== prompt.id))
    }
  }

  useEvents((e) => {
    switch (e.type) {
      case 'app_closing':
        setClosing(true)
        break
      case 'close_cancelled':
        setClosing(false)
        toast(e.message)
        break
      case 'runtimes':
        setRuntimes(e.runtimes)
        loadUsage()
        break
      case 'notebook_changed':
        if (e.source !== 'ui' && e.source !== 'execution') loadNotebooks()
        if (e.source === 'mcp' || e.source === 'create') setSelected((s) => s ?? e.notebook_id)
        break
      case 'notebook_deleted':
        loadNotebooks()
        setSelected((s) => (s === e.notebook_id ? null : s))
        break
      case 'runtime_status':
        if (e.status === 'error') toast(`Runtime : ${e.error}`)
        if (e.status === 'setup_error') toast('Échec du setup du runtime (voir les paquets pip / code de setup).')
        if (e.status === 'lost') toast("Le runtime a été arrêté par Colab. Relancez une cellule pour en allouer un nouveau.", 'info')
        break
      case 'runtime_auto_stopped':
        toast(`Runtime ${e.accelerator}${e.notebook_id ? ` (${e.notebook_id})` : ''} libéré après ${e.minutes} min d'inactivité.`, 'info')
        break
      case 'error':
        toast(e.message)
        break
      case 'update_available':
        setUpdate(e as unknown as UpdateStatus)
        break
      case 'drive_auth_required':
      case 'drive_auth_done':
      case 'drive_auth_failed':
        setDrivePrompts(prompts=>[...prompts.filter(p=>p.id!==e.id),e])
        break
      case 'upload_requests':
        setUploadRequests(e.requests)
        break
      case 'upload_progress':
        setTransfers((list) => {
          const transfer: Transfer = e.transfer
          const updated = [transfer, ...list.filter((item) => item.id !== transfer.id)]
            .sort((a, b) => b.started_at - a.started_at)
          const active = updated.filter((item) => item.finished_at === null)
          return [...active, ...updated.filter((item) => item.finished_at !== null).slice(0, 50)]
        })
        break
      case 'mcp_call':
        setActivity((list) => {
          const i = list.findIndex((a) => a.id === e.id)
          if (i >= 0) {
            const copy = [...list]
            copy[i] = { ...copy[i], ...e }
            return copy
          }
          return [e, ...list].slice(0, 100)
        })
        if (e.status === 'running' && e.arguments?.notebook_id) setSelected(e.arguments.notebook_id)
        break
    }
  })

  if (!auth) return null
  if (!auth.authenticated) return <><Login status={auth} onDone={setAuth} /><button className="login-journal" onClick={()=>setGlobalLogs(true)}>Journal de l’application</button>{globalLogs&&<div className="modal-backdrop"><div className="modal log-modal"><button onClick={()=>setGlobalLogs(false)}>Fermer</button><LogsPanel/></div></div>}</>

  const selectedExists = selected && notebooks.some((n) => n.id === selected)
  const runningAgent = activity.some((a) => a.status === 'running')
  const focusedRuntime=selectedRuntime?runtimes.find(r=>r.endpoint===selectedRuntime)??null:selectedExists&&current?.id===selected?current.runtime:null
  const activeTransfers=new Set([...transfers,...uploadQueue].filter(t=>['queued','sending','finishing'].includes(t.status)).map(t=>t.id)).size

  return (
    <div className={`app ${panelOpen ? 'with-panel' : ''}`}>
      <header className="topbar">
        <div className="brand">
          <img src="/favicon.svg" width={22} height={22} alt="" />
          ColabConnect
        </div>
        {!connected && <span className="status-pill busy">Reconnexion au serveur…</span>}
        <div className="spacer" />
        <a className="button" href={documentationUrl} target="_blank" rel="noopener noreferrer" title="Ouvrir l’aide du panneau courant (F1)">Aide</a>
        <button onClick={()=>{setTab('transfers');setPanelOpen(true)}}><Upload size={14}/>Transferts {activeTransfers>0&&<span className="badge on">{activeTransfers}</span>}</button>
        <button onClick={()=>{setGlobalLogs(true)}}>Journal de l’app</button>
        {usage?.balance != null && (
          <span className="usage" title="Unités de calcul Colab">
            {usage.balance.toFixed(1)} UC{usage.rate_per_hour ? ` · ${usage.rate_per_hour.toFixed(2)}/h` : ''}
          </span>
        )}
        <span className="account" title={auth.token_storage ? `Jeton Google : ${auth.token_storage}` : undefined}>{auth.email ?? (auth.method === 'adc' ? 'gcloud ADC' : 'Compte Google')}</span>
        {update?.update_available && (
          <button className="update-badge" onClick={() => setShowSettings(true)} title="Mise à jour disponible">
            <ArrowUpCircle size={14} /> v{update.latest}
          </button>
        )}
        <button className="icon" title="Paramètres" onClick={() => setShowSettings(true)}>
          <Settings size={16} />
        </button>
        <button
          className="icon"
          title="Se déconnecter"
          onClick={async () => {
            if (confirm('Se déconnecter du compte Google ?')) setAuth(await api.logout())
          }}
        >
          <LogOut size={16} />
        </button>
        <button className="icon" title={panelOpen ? 'Masquer le panneau' : 'Afficher le panneau'} onClick={() => setPanelOpen((v) => !v)}>
          {panelOpen ? <PanelRightClose size={16} /> : <PanelRightOpen size={16} />}
        </button>
      </header>

      <div className="drive-prompts"><DriveConsent prompts={drivePrompts} onError={toast}/></div>

      <Sidebar
        notebooks={notebooks}
        runtimes={runtimes}
        selected={selectedRuntime?null:selected}
        onSelect={id=>{setSelectedRuntime(null);setSelected(id)}}
        selectedRuntime={selectedRuntime}
        onSelectRuntime={endpoint=>{setSelectedRuntime(endpoint);setTab('resources');setPanelOpen(true)}}
        onChanged={() => {
          loadNotebooks()
          loadRuntimes(false)
        }}
        onError={toast}
      />

      <main className="main">
        {uploadRequests.map((prompt) => {
          const sending = Boolean(prompt.active) || handlingUploads.includes(prompt.id)
          return (
            <section key={prompt.id} className="upload-request" aria-label="Demande d’envoi du notebook">
              <div>
                <strong>{prompt.notebook_id ?? 'Le notebook'}</strong>
                <div className="muted">Fichiers demandés dans <code>/{prompt.directory}</code></div>
              </div>
              {sending ? <span role="status"><Loader2 size={14} className="spin" /> Envoi en cours</span> : (
                <>
                  <label className="button upload-picker">
                    <Upload size={14} /> Choisir les fichiers
                    <input type="file" multiple aria-label="Choisir les fichiers pour le notebook" onChange={(event) => {
                      const files = Array.from(event.target.files ?? [])
                      event.target.value = ''
                      handleUploadRequest(prompt, files)
                    }} />
                  </label>
                  <button onClick={() => handleUploadRequest(prompt)}>Annuler</button>
                </>
              )}
            </section>
          )
        })}
        {selectedRuntime&&focusedRuntime ? <div className="runtime-overview"><h2>{focusedRuntime.accelerator==='NONE'?'CPU':focusedRuntime.accelerator} · Runtime Colab</h2><code>{focusedRuntime.endpoint}</code><p>{focusedRuntime.managed?'Créé par ColabConnect':'Runtime externe · ouvert depuis Colab web ou une autre application'}</p><p className="muted">{focusedRuntime.kernel_connected?`Kernel : ${focusedRuntime.kernel_state}`:'Les mesures et fichiers sont accessibles sans créer ni démarrer un kernel.'}</p><a className="button" href={focusedRuntime.colab_url} target="_blank" rel="noreferrer">Ouvrir dans Colab</a>
          <div className="runtime-actions"><button onClick={async()=>{try{const nb=await api.createNotebook('Runtime '+focusedRuntime.accelerator,focusedRuntime.accelerator,focusedRuntime.high_mem);await api.attach(nb.id,focusedRuntime.endpoint);setSelectedRuntime(null);setSelected(nb.id);void loadNotebooks();void loadRuntimes(false)}catch(e){toast((e as Error).message)}}}>Créer un notebook lié à ce runtime</button></div>
          <p className="muted small">Cliquez sur Fichiers, Ressources ou Journal à droite pour inspecter cette VM. Son rattachement est facultatif.</p></div> : selectedExists ? (
          <NotebookView
            key={selected}
            notebookId={selected!}
            runtimes={runtimes}
            dark={dark}
            onError={toast}
            onNotebookLoaded={setCurrent}
            onRenamed={(id) => {
              loadNotebooks()
              setSelected(id)
            }}
          />
        ) : (
          <div className="empty-state">
            <h2>Aucun notebook ouvert</h2>
            <p className="muted">Créez ou importez un notebook dans la barre latérale, ou demandez à votre agent IA via MCP.</p>
          </div>
        )}
      </main>

      {panelOpen && (
        <aside className="panel">
          <div className="tabs">
            <button className={tab === 'files' ? 'active' : ''} onClick={() => setTab('files')}>
              <FolderOpen size={14} /> Fichiers
            </button>
            <button className={tab === 'resources' ? 'active' : ''} onClick={() => setTab('resources')}>
              <Activity size={14} /> Ressources
            </button>
            <button className={tab === 'mcp' ? 'active' : ''} onClick={() => setTab('mcp')}>
              <Bot size={14} /> Agent MCP {runningAgent && <span className="dot" />}
            </button>
            <button className={tab==='logs'?'active':''} onClick={()=>setTab('logs')}>Journal</button>
            <button className={tab==='transfers'?'active':''} onClick={()=>setTab('transfers')}>Transferts</button>
          </div>
          <div className="panel-body">
            {tab === 'files' && <FilesPanel key={focusedRuntime?.endpoint} runtime={focusedRuntime} transfers={transfers} onError={toast} />}
            {tab === 'resources' && <ResourceMonitor key={focusedRuntime?.endpoint} runtime={focusedRuntime} />}
            {tab === 'mcp' && <><McpSessions notebookId={selectedRuntime?null:selected}/><McpPanel info={info} activity={activity.filter(a=>selectedRuntime||!selected||a.notebook_id===selected)} /></>}
            {tab==='logs'&&<LogsPanel notebookId={selectedRuntime?null:selected} endpoint={selectedRuntime??undefined}/>}
            {tab==='transfers'&&<TransferCenter transfers={transfers}/>}
          </div>
        </aside>
      )}

      {globalLogs&&<div className="modal-backdrop"><div className="modal log-modal"><div className="modal-head"><h2>Journal complet de l’application</h2><button onClick={()=>setGlobalLogs(false)}>Fermer</button></div><LogsPanel/></div></div>}
      {showSettings && (
        <AppSettingsDialog
          onClose={() => setShowSettings(false)}
          onError={toast}
          update={update}
          onUpdateStatus={setUpdate}
          onOpened={onUpdateOpened}
        />
      )}

      {closing && <div className="modal-backdrop"><div className="modal"><Loader2 className="spin" /> Enregistrement et fermeture pour la mise à jour…</div></div>}
      <div className="toasts">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`} onClick={() => setToasts((l) => l.filter((x) => x.id !== t.id))}>
            {t.message}
          </div>
        ))}
      </div>
    </div>
  )
}
