import { useEffect, useState } from 'react'
import { type Transfer } from '../api'
import { cancelJob, clearFinishedJobs, retryJob, useUploadQueue } from '../transfers'
import { bytes } from './ObservabilityPanels'

const labels:Record<Transfer['status'],string>={queued:'En attente',sending:'Envoi en cours',finishing:'Validation sur Colab',done:'Terminé',error:'Échec',cancelled:'Annulé'}
export function TransferCenter({transfers,endpoint,compact=false}:{transfers:Transfer[];endpoint?:string;compact?:boolean}){
  const jobs=useUploadQueue(),[,tick]=useState(0)
  const merged=new Map<string,any>(jobs.map(job=>[job.id,job]))
  transfers.forEach(transfer=>{const local=merged.get(transfer.id);merged.set(transfer.id,{...local,...transfer,sent:Math.max(transfer.sent,local?.sent??0),finished_at:transfer.finished_at??local?.finished_at,status:transfer.status==='done'?'done':local&&['done','error','cancelled'].includes(local.status)?local.status:transfer.status})})
  const rows=[...merged.values()].filter(item=>!endpoint||item.endpoint===endpoint).sort((a,b)=>Number(['queued','sending','finishing'].includes(b.status))-Number(['queued','sending','finishing'].includes(a.status))||b.started_at-a.started_at)
  const active=rows.filter(item=>['queued','sending','finishing'].includes(item.status))
  useEffect(()=>{if(!active.length)return;const timer=setInterval(()=>tick(x=>x+1),1000);return()=>clearInterval(timer)},[active.length])
  return <section className={`transfer-center ${compact?'compact':'pad'}`} aria-label="File des transferts">
    <div className="section-title"><h3>Transferts {active.length>0&&<span className="badge on">{active.length} en cours / attente</span>}</h3>{jobs.some(j=>['done','error','cancelled'].includes(j.status))&&<button onClick={clearFinishedJobs}>Effacer terminés</button>}</div>
    {!rows.length&&<p className="muted small">Les fichiers choisis apparaissent ici immédiatement, avant leur envoi.</p>}
    {rows.slice(0,compact?8:100).map(item=>{
      const local=jobs.find(job=>job.id===item.id),elapsed=Math.max(1,(item.finished_at??Date.now()/1000)-item.started_at),speed=item.sent/elapsed
      return <article className={`transfer-card ${item.status}`} key={item.id}><div className="section-title"><b title={item.path}>{item.path.split('/').at(-1)}</b><span className="small">{labels[item.status as Transfer['status']]}</span></div>
        <small className="muted">{item.endpoint} · {new Date(item.started_at*1000).toLocaleTimeString()}</small>
        <progress value={item.sent} max={item.size||1} aria-label={`Progression ${item.path}`} />
        <div className="small transfer-numbers"><span>Colab : {bytes(item.sent)} / {bytes(item.size)}</span><span>{speed>0?`${bytes(speed)}/s`:''}</span></div>
        {item.received>item.sent&&item.status==='sending'&&<p className="muted small">Reçu par le pont : {bytes(item.received)} · confirmation Colab en attente</p>}
        {item.status==='sending'&&speed>0&&<span className="muted small">Temps restant estimé : {Math.ceil((item.size-item.sent)/speed)} s</span>}
        {item.error&&<pre className="upload-error">{item.error}</pre>}
        <div className="transfer-actions">{local&&['queued','sending','finishing'].includes(item.status)&&<button onClick={()=>cancelJob(local)}>Annuler</button>}
          {local&&['error','cancelled'].includes(item.status)&&<button onClick={()=>retryJob(local)}>Réessayer</button>}</div>
      </article>
    })}
  </section>
}
