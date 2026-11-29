import { useEffect, useRef, useState } from 'react'
import { api, type Runtime } from '../api'
import { useEvents } from '../events'

export function bytes(value: number | null | undefined) {
  if (value == null) return '—'
  const units = ['o', 'Kio', 'Mio', 'Gio', 'Tio']
  const power = Math.min(4, Math.floor(Math.log2(Math.max(1, value)) / 10))
  return `${(value / 1024 ** power).toFixed(power ? 1 : 0)} ${units[power]}`
}
const snapshots = new Map<string, any>()
const METRICS = [
  { key: 'cpu', label: 'CPU', color: '#e88725' }, { key: 'ram', label: 'RAM', color: '#488ee9' },
  { key: 'gpu', label: 'GPU', color: '#ae7be8' }, { key: 'vram', label: 'VRAM', color: '#36ad91' },
  { key: 'disk', label: 'Disque', color: '#dc6785' },
]
function ratio(point: any, key: string): number | null {
  if (point[key] == null) return null
  return ['cpu', 'gpu'].includes(key) ? point[key] : point[`${key}_total`] ? point[key] / point[`${key}_total`] : null
}

export function ResourcesPanel({ runtime }: { runtime: Runtime | null }) {
  const endpoint = runtime?.endpoint
  const [data, setData] = useState<any>(() => endpoint ? snapshots.get(endpoint) : null)
  const [error, setError] = useState<string | null>(null)
  const [points, setPoints] = useState<any[]>([])
  const [hours, setHours] = useState(24)
  const [bucket, setBucket] = useState(15)
  const [visible, setVisible] = useState(METRICS.map(m => m.key))
  const [hover, setHover] = useState<any>(null)
  const [loading, setLoading] = useState(false)
  const refresh = useRef<() => void>(() => {})
  useEffect(() => {
    setData(endpoint ? snapshots.get(endpoint) ?? null : null)
    setPoints([]); setError(null); setHover(null)
  }, [endpoint])
  useEffect(() => {
    if (!endpoint) return
    let alive = true, timer = 0, running = false
    const tick = async () => {
      if (running) return
      running = true; setLoading(true)
      await Promise.allSettled([
        api.resources(endpoint).then(value => {
          if (!alive) return
          setError(value.error ?? value.cpu?.error ?? null)
          setData((old: any) => {
            const next = { ...old, ...value }
            if (value.cpu?.utilization == null && old?.cpu?.utilization != null) next.cpu = { ...old.cpu, error: value.cpu?.error }
            snapshots.set(endpoint, next)
            return next
          })
        }).catch(cause => { if (alive) setError(cause.message) }),
        api.resourceHistory(endpoint, hours).then(history => {
          if (!alive) return
          setPoints(history.points); setBucket(history.bucket_seconds)
          const last = history.points.filter((p: any) => p.ram_total != null).at(-1)
          if (last) setData((old: any) => old ?? { updated_at: last.ts, stale: true,
            memory: { totalBytes: last.ram_total, freeBytes: last.ram_total - last.ram },
            cpu: { utilization: last.cpu }, gpus: last.vram_total ? [{ gpuUtilization: last.gpu, memoryUsedBytes: last.vram, memoryTotalBytes: last.vram_total }] : [],
            disks:last.disk_total?[{filesystem:{totalBytes:last.disk_total,usedBytes:last.disk}}]:[] })
        }).catch(cause => { if (alive) setError(cause.message) }),
      ])
      running = false
      if (alive) { setLoading(false); timer = window.setTimeout(tick, 5000) }
    }
    refresh.current = () => { clearTimeout(timer); void tick() }
    void tick()
    return () => { alive = false; clearTimeout(timer) }
  }, [endpoint, hours])
  const gpus = data?.gpus ?? []
  const disks = (data?.disks ?? []).filter((d: any) => d.filesystem).map((d: any) => d.filesystem)
  const current: any = { cpu: data?.cpu?.utilization, ram: data?.memory?.totalBytes != null ? data.memory.totalBytes - data.memory.freeBytes : null,
    ram_total: data?.memory?.totalBytes, gpu: gpus.length ? Math.max(...gpus.map((g: any) => g.gpuUtilization ?? 0)) : null,
    vram: gpus.length ? gpus.reduce((sum: number, g: any) => sum + (g.memoryUsedBytes ?? 0), 0) : null,
    vram_total: gpus.reduce((sum: number, g: any) => sum + (g.memoryTotalBytes ?? 0), 0),
    disk: disks.length ? disks.reduce((s: number, d: any) => s + d.usedBytes, 0) : null,
    disk_total: disks.reduce((s: number, d: any) => s + d.totalBytes, 0) }
  const end = Date.now() / 1000, start = end - hours * 3600
  const x = (ts: number) => 36 + (ts - start) / (end - start) * 724
  const y = (value: number) => 164 - Math.min(1, Math.max(0, value)) * 140
  const valueLabel = (point: any, key: string) => ['cpu', 'gpu'].includes(key)
    ? point[key] == null ? '—' : `${(point[key] * 100).toFixed(1)} %`
    : `${bytes(point[key])} / ${bytes(point[`${key}_total`])}`
  return <div className="pad resources resource-monitor">
    <div className="section-title"><h3>Consommation</h3><button onClick={() => refresh.current()} disabled={loading || !endpoint}>{loading ? 'Actualisation…' : 'Actualiser'}</button></div>
    {!endpoint && <p className="muted small">Sélectionnez un notebook connecté ou un runtime Colab.</p>}
    {error && <div className="sample-warning" role="alert">Actualisation échouée · {error}<br />Les dernières mesures restent affichées.</div>}
    <p className="muted small">{data?.updated_at ? `Dernière mesure : ${new Date(data.updated_at * 1000).toLocaleString()}${error || data.stale ? ' · ancienne mesure' : ''}` : 'En attente des premières mesures…'}</p>
    {METRICS.map(metric => <div className="bar-row" key={metric.key}>
      <div className="bar-label"><span>{metric.label}{metric.key === 'cpu' && data?.cpu?.cores ? ` · ${data.cpu.cores} cœurs` : ''}</span><span className="small muted">{valueLabel(current, metric.key)}</span></div>
      <div className={`bar ${ratio(current, metric.key) == null ? 'unknown' : ''}`}><div style={{ width: `${(ratio(current, metric.key) ?? 0) * 100}%`, background: metric.color }} /></div>
    </div>)}
    <div className="section-title history-title"><h3>Évolution dans le temps</h3><select aria-label="Période de l’historique" value={hours} onChange={e => setHours(Number(e.target.value))}>
      {[[1,'1 h'],[6,'6 h'],[24,'24 h'],[168,'7 jours'],[720,'30 jours']].map(([value,label]) => <option key={value} value={value}>{label}</option>)}
    </select></div>
    <div className="chart-legend">{METRICS.map(m => <button key={m.key} aria-pressed={visible.includes(m.key)} onClick={() => setVisible(items => items.includes(m.key) ? items.filter(k => k !== m.key) : [...items,m.key])}><i style={{background:m.color, opacity: visible.includes(m.key) ? 1 : .2}} />{m.label}</button>)}</div>
    <svg className="resource-chart" viewBox="0 0 800 195" role="img" aria-label="Historique CPU, RAM, GPU, VRAM et disque en pourcentage" onPointerLeave={() => setHover(null)} onPointerMove={e => {
      if (!points.length) return
      const rect = e.currentTarget.getBoundingClientRect(), target = start + (((e.clientX-rect.left)/rect.width*800-36)/724)*(end-start)
      setHover(points.reduce((best,p) => Math.abs(p.ts-target)<Math.abs(best.ts-target) ? p : best, points[0]))
    }}>
      {[0,.25,.5,.75,1].map(v => <g key={v}><line x1="36" x2="760" y1={y(v)} y2={y(v)} className="chart-grid" /><text x="0" y={y(v)+4}>{v*100}%</text></g>)}
      {METRICS.filter(m => visible.includes(m.key)).map(m => {
        let lift = true
        const path = points.map(p => { const value=ratio(p,m.key); if(value==null){lift=true;return ''} const segment=`${lift?'M':'L'}${x(p.ts).toFixed(2)},${y(value).toFixed(2)}`;lift=false;return segment }).join(' ')
        return <path key={m.key} d={path} fill="none" stroke={m.color} strokeWidth="2" vectorEffect="non-scaling-stroke" />
      })}
      {hover && <line x1={x(hover.ts)} x2={x(hover.ts)} y1="24" y2="164" className="chart-cursor" />}
      <text x="36" y="190">{new Date(start*1000).toLocaleString([], {month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'})}</text>
      <text x="760" y="190" textAnchor="end">Maintenant</text>
    </svg>
    {hover && <div className="chart-tooltip"><b>{new Date(hover.ts*1000).toLocaleString()}</b>{METRICS.filter(m=>visible.includes(m.key)).map(m=><span key={m.key} style={{color:m.color}}>{m.label} : {valueLabel(hover,m.key)}</span>)}</div>}
    <p className="muted small">{points.length ? `${points.length} points · moyennes par ${bucket < 60 ? `${bucket} s` : `${Math.round(bucket/60)} min`}` : 'L’historique se construit à partir des mesures réellement reçues.'} · Conservation 30 jours. Collecte même panneau fermé.</p>
  </div>
}

export function LogsPanel({ notebookId, endpoint }: { notebookId?: string | null; endpoint?: string }) {
  const [scope,setScope] = useState('notebook'), [q,setQ] = useState(''), [level,setLevel] = useState(''), [since,setSince] = useState('')
  const [rows,setRows] = useState<any[]>([]), [more,setMore] = useState(false), [error,setError] = useState('')
  const [detail,setDetail] = useState<number|null>(null)
  const filter = { q, level, notebook_id: scope==='notebook' ? notebookId ?? undefined : undefined, endpoint: scope==='notebook' ? endpoint : undefined, since: since ? new Date(since).getTime()/1000 : undefined }
  const query = JSON.stringify(filter)
  const load = async (older=false) => {
    try {
      const result = await api.logs({...filter, before: older ? rows.at(-1)?.id : undefined})
      setRows(old => older ? [...old,...result.entries] : result.entries); setMore(result.has_more); setError(result.write_error ?? '')
    } catch(cause) { setError((cause as Error).message) }
  }
  useEffect(()=>{const timer=window.setTimeout(()=>void load(),250);const poll=window.setInterval(()=>void load(),5000);return()=>{clearTimeout(timer);clearInterval(poll)}},[query])
  return <div className="pad journal">
    <div className="section-title"><h3>Journal horodaté</h3><a className="button" href={api.logDownloadUrl(filter)}>Exporter</a></div>
    <div className="log-filters"><select aria-label="Portée du journal" value={scope} onChange={e=>setScope(e.target.value)}><option value="notebook">{notebookId || endpoint ? 'Ce notebook / runtime' : 'Application'}</option><option value="all">Toute l’application</option></select>
      <select aria-label="Niveau du journal" value={level} onChange={e=>setLevel(e.target.value)}><option value="">Tous les niveaux</option><option>ERROR</option><option>WARNING</option><option>INFO</option></select></div>
    <input type="search" aria-label="Rechercher dans les journaux" placeholder="Rechercher un message, une erreur…" value={q} onChange={e=>setQ(e.target.value)} />
    <label className="muted small">Depuis <input type="datetime-local" value={since} onChange={e=>setSince(e.target.value)} /></label>
    {error && <p role="alert" className="error-box">{error}</p>}
    <p className="small muted">{rows.length} entrées affichées · Conservation 30 jours · Heures locales</p>
    <div className="journal-entries">{rows.map(row=><div className={`journal-entry ${row.level}`} key={row.id}>
      <button className="journal-summary" onClick={()=>setDetail(detail===row.id?null:row.id)}><time>{new Date(row.ts*1000).toLocaleString()}</time><strong>{row.level}</strong><span>{row.message}</span><small>{row.category}{row.notebook_id ? ` · ${row.notebook_id}` : ''}</small></button>
      {detail===row.id && <pre>{JSON.stringify(JSON.parse(row.detail),null,2)}</pre>}
    </div>)}</div>
    {!rows.length && <p className="muted">Aucune entrée correspondant aux filtres.</p>}
    {more && <button onClick={()=>void load(true)}>Charger les entrées précédentes</button>}
  </div>
}

export function McpSessions({ notebookId }: { notebookId?: string | null }) {
  const [sessions,setSessions]=useState<any[]>([]),[error,setError]=useState('')
  const load=()=>api.mcpConnections(notebookId??undefined).then(setSessions).catch(c=>setError(c.message))
  useEffect(()=>{void load();const timer=setInterval(load,3000);return()=>clearInterval(timer)},[notebookId])
  useEvents(e=>{if(e.type==='mcp_connections')void load()})
  return <section className="pad mcp-sessions"><h3>{notebookId ? 'Sessions MCP de ce notebook' : 'Sessions MCP ouvertes'}</h3>{error && <p className="error-box">{error}</p>}
    {!sessions.length && <p className="muted small">Aucune session {notebookId?'ayant utilisé ce notebook':'ouverte'}.</p>}
    {sessions.map(session=><article className="session-card" key={session.id}><div><b>{session.name}</b> <span className={`badge ${session.state==='busy'?'on':''}`}>{session.state==='busy'?'En cours':session.state==='quiet'?'Sans activité récente':'Ouverte'}</span></div><small className="muted">Dernière activité : {new Date(session.last_seen*1000).toLocaleString()} · {session.version ?? ''}</small>
      {session.active_calls.map((call:any,i:number)=><p key={i}><code>{call.tool}</code> · {call.notebook_id??'application'}</p>)}<details><summary className="small muted">Détails de la session</summary><code>{session.id}</code><p>Notebooks : {session.notebooks.join(', ')||'aucun appel notebook'}</p></details></article>)}
    <p className="muted small">Une session silencieuse ne prouve pas que le client est encore joignable ; la dernière activité est indiquée.</p>
  </section>
}
