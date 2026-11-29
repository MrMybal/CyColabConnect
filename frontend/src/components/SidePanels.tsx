import { Check, Copy, Download, File, Folder, Loader2, RefreshCw, Trash2, Upload } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { api, sendFiles, type AppEvent, type FileEntry, type Info, type Runtime, type Transfer } from '../api'
import { useEvents } from '../events'
import { TransferCenter } from './TransferCenter'

const directoryCache=new Map<string,FileEntry[]>()

// -- files ------------------------------------------------------------------------

export function FilesPanel({ runtime, transfers, onError }: {
  runtime: Runtime | null; transfers: Transfer[]; onError: (m: string) => void
}) {
  const [path, setPath] = useState('content')
  const [files, setFiles] = useState<FileEntry[] | null>(null)
  const [loading, setLoading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const input = useRef<HTMLInputElement>(null)
  const endpoint = runtime?.endpoint
  const [listingError,setListingError]=useState('')
  const activeRequest=useRef<AbortController|null>(null)
  const generation=useRef(0)
  const inFlight=useRef(false)

  const load = useCallback(async () => {
    if (!endpoint||inFlight.current) return
    inFlight.current=true
    activeRequest.current?.abort()
    const controller=activeRequest.current=new AbortController(),requestId=++generation.current
    setLoading(true)
    try {
      const result=await api.files(endpoint,path,controller.signal)
      if(requestId!==generation.current)return
      directoryCache.set(`${endpoint}:${path}`,result);setFiles(result);setListingError('')
    } catch (e) {
      if((e as Error).name!=='AbortError'&&requestId===generation.current)setListingError((e as Error).message)
    } finally {
      if(requestId===generation.current){setLoading(false);inFlight.current=false}
    }
  }, [endpoint, path, onError])

  useEffect(() => {
    setFiles(directoryCache.get(`${endpoint}:${path}`)??null)
    void load()
    const poll=window.setInterval(()=>{if(!document.hidden&&!inFlight.current)void load()},3000)
    return()=>{clearInterval(poll);activeRequest.current?.abort();inFlight.current=false;generation.current++}
  }, [load])

  useEvents((event) => {
    if(event.type==='files_changed'&&event.endpoint===endpoint){void load();return}
    if(['cell_status','execution_status'].includes(event.type)&&!['running','queued'].includes(event.status)){void load();return}
    if (event.type !== 'upload_progress') return
    const transfer = event.transfer as Transfer
    if (transfer.endpoint === endpoint && transfer.status === 'done' && transfer.path.slice(0, transfer.path.lastIndexOf('/') + 1) === (path ? `${path}/` : '')) {
      load()
    }
  })

  if (!endpoint) return (
    <>
      <p className="muted pad">Connectez le notebook à un runtime pour parcourir ses fichiers.</p>
      <UploadLog transfers={transfers} />
    </>
  )

  const upload = async (list: FileList | null) => {
    if (!list?.length || uploading) return
    setUploading(true)
    setErrors([])
    const failures = await sendFiles(endpoint, path, Array.from(list))
    setErrors(failures)
    setUploading(false)
    if (input.current) input.current.value = ''
  }

  const parts = path.split('/').filter(Boolean)

  return (
    <div
      className={`files ${dragging ? 'dragging' : ''}`}
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDragging(false)
        upload(e.dataTransfer.files)
      }}
    >
      <div className="files-head">
        <div className="crumbs">
          <button onClick={() => setPath('')}>/</button>
          {parts.map((p, i) => (
            <button key={i} onClick={() => setPath(parts.slice(0, i + 1).join('/'))}>
              {p}/
            </button>
          ))}
        </div>
        <button className="icon" title="Rafraîchir" onClick={load}>
          {loading ? <Loader2 size={14} className="spin" /> : <RefreshCw size={14} />}
        </button>
        <button title="Envoyer des fichiers" disabled={uploading} onClick={() => input.current?.click()}>
          <Upload size={14} /> Envoyer
        </button>
        <input ref={input} type="file" multiple hidden onChange={(e) => upload(e.target.files)} />
      </div>
      <UploadLog transfers={transfers.filter((transfer) => transfer.endpoint === endpoint)} />
      {listingError&&<p className="sample-warning" role="alert">Actualisation des fichiers échouée · {listingError}. Dernière liste conservée.</p>}
      {errors.filter((error) => !transfers.some((transfer) => `/${transfer.path} · ${transfer.error}` === error)).map((error) => (
        <p key={error} className="upload-error" role="alert">{error}</p>
      ))}
      <ul className="file-list">
        {parts.length > 0 && (
          <li onClick={() => setPath(parts.slice(0, -1).join('/'))}>
            <Folder size={14} /> ..
          </li>
        )}
        {files?.map((f) => (
          <li key={f.path} onClick={() => f.type === 'directory' && setPath(f.path)} className={f.type}>
            {f.type === 'directory' ? <Folder size={14} /> : <File size={14} />}
            <span className="fname">{f.name}</span>
            {f.type !== 'directory' && (
              <>
                <span className="muted small">{formatBytes(f.size)}</span>
                <a className="button icon" title="Télécharger" href={api.downloadUrl(endpoint, f.path)} onClick={(e) => e.stopPropagation()}>
                  <Download size={13} />
                </a>
                <button
                  className="icon danger"
                  title="Supprimer"
                  onClick={async (e) => {
                    e.stopPropagation()
                    if (!confirm(`Supprimer ${f.path} du runtime ?`)) return
                    try {
                      await api.deleteFile(endpoint, f.path)
                    } catch (err) {
                      onError((err as Error).message)
                    }
                    load()
                  }}
                >
                  <Trash2 size={13} />
                </button>
              </>
            )}
          </li>
        ))}
        {files?.length === 0 && <li className="muted">Dossier vide — glissez des fichiers ici.</li>}
      </ul>
    </div>
  )
}

function UploadLog({ transfers }: { transfers: Transfer[] }) {
  return <TransferCenter transfers={transfers} compact />
}

export { ResourcesPanel } from './ObservabilityPanels'

// -- MCP -----------------------------------------------------------------------------------

function CopyBlock({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  return (
    <div className="copy-block">
      <pre>{text}</pre>
      <button
        className="icon"
        title="Copier"
        onClick={() => {
          navigator.clipboard.writeText(text)
          setDone(true)
          setTimeout(() => setDone(false), 1200)
        }}
      >
        {done ? <Check size={13} /> : <Copy size={13} />}
      </button>
    </div>
  )
}

export function McpPanel({ info, activity }: { info: Info | null; activity: AppEvent[] }) {
  const url = info?.mcp_url ?? 'http://127.0.0.1:8420/mcp'
  const stdio = JSON.stringify(
    {
      mcpServers: {
        colabconnect: info?.mcp_stdio ?? { command: 'uv', args: ['--directory', '<chemin>/backend', 'run', 'colabconnect', 'mcp-stdio'] },
      },
    },
    null,
    2,
  )
  return (
    <div className="pad mcp">
      <p>
        Le serveur MCP tourne dans cette app : l'agent manipule les mêmes notebooks et runtimes, et vous voyez ses actions en direct.
      </p>
      <details className="mcp-setup" open={activity.length === 0}>
        <summary>Connecter un agent</summary>
        <h4>Claude Code</h4>
        <CopyBlock text={`claude mcp add --transport http colabconnect ${url}`} />
        <h4>Gemini CLI (settings.json)</h4>
        <CopyBlock text={JSON.stringify({ mcpServers: { colabconnect: { httpUrl: url } } }, null, 2)} />
        <h4>Clients stdio (Claude Desktop…)</h4>
        <CopyBlock text={stdio} />
        <p className="muted small">Le proxy stdio nécessite que ColabConnect soit lancé.</p>
      </details>

      <h4>Activité de l'agent</h4>
      {activity.length === 0 && <p className="muted small">Aucun appel pour l'instant.</p>}
      <ul className="activity">
        {activity.map((a) => (
          <li key={a.id} className={a.status}>
            <div>
              <code>{a.tool}</code>
              <span className="muted small">
                {a.status === 'running' ? <Loader2 size={11} className="spin" /> : a.status === 'error' ? 'erreur' : `${(a.duration ?? 0).toFixed(1)}s`}
              </span>
            </div>
            {a.arguments && Object.keys(a.arguments).length > 0 && (
              <div className="args small">
                {Object.entries(a.arguments)
                  .map(([k, v]) => `${k}=${typeof v === 'string' ? v : JSON.stringify(v)}`)
                  .join('  ')}
              </div>
            )}
            {a.error && <div className="err small">{a.error}</div>}
          </li>
        ))}
      </ul>
    </div>
  )
}

export function formatBytes(n: number | null | undefined) {
  if (n == null) return ''
  const units = ['o', 'Ko', 'Mo', 'Go', 'To']
  let i = 0
  while (n >= 1024 && i < units.length - 1) {
    n /= 1024
    i++
  }
  return `${n.toFixed(i && n < 10 ? 1 : 0)} ${units[i]}`
}
