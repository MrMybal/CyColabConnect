import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'

export function DriveConsent({prompts,onError}:{prompts:any[];onError:(message:string)=>void}){
  const windows=useRef(new Map<string,Window>()),[blocked,setBlocked]=useState<string|null>(null),[dismissed,setDismissed]=useState<string[]>([])
  const action=useCallback(async(id:string,kind:'retry'|'cancel')=>{try{await api.driveAction(id,kind)}catch(error){onError((error as Error).message)}},[onError])
  useEffect(()=>{for(const prompt of prompts)if(['done','error','cancelled'].includes(prompt.status)){windows.current.get(prompt.id)?.close();windows.current.delete(prompt.id)}},[prompts])
  useEffect(()=>{
    const timer=window.setInterval(()=>{for(const prompt of prompts){
      if(prompt.status!=='waiting')continue
      const popup=windows.current.get(prompt.id)
      try{if(popup?.closed){windows.current.delete(prompt.id);void action(prompt.id,'retry')}}catch{/* The manual confirmation remains available across browser isolation policies. */}
    }},500)
    return()=>window.clearInterval(timer)
  },[prompts,action])
  return <>{prompts.filter(prompt=>!['done','cancelled'].includes(prompt.status)&&!dismissed.includes(prompt.id)).map(prompt=><section className={`drive-consent ${prompt.status==='error'?'failed':''}`} key={prompt.id} role="status">
    <div><b>Google Drive · {prompt.notebook_id??prompt.endpoint}</b><p>{prompt.status==='error'?prompt.error:prompt.status==='checking'?'Transmission de l’autorisation au runtime Colab…':'Autorisez l’accès avec le même compte Google que ColabConnect, puis fermez la fenêtre Google ou cliquez sur « J’ai autorisé · Vérifier ».'}</p></div>
    {prompt.status!=='error'&&<><button className="primary" onClick={()=>{
      const existing=windows.current.get(prompt.id);if(existing&&!existing.closed){existing.focus();return}
      if(!prompt.url||prompt.status!=='waiting')return
      const popup=window.open(prompt.url,`colabconnect-drive-${prompt.id}`,'popup=yes,width=620,height=780,resizable=yes,scrollbars=yes')
      if(popup){windows.current.set(prompt.id,popup);setBlocked(null)}else setBlocked(prompt.id)
    }} disabled={prompt.status!=='waiting'}>Ouvrir la fenêtre Google</button><button disabled={prompt.status!=='waiting'} onClick={()=>void action(prompt.id,'retry')}>J’ai autorisé · Vérifier</button><button onClick={()=>void action(prompt.id,'cancel')}>Annuler</button></>}
    {prompt.status==='error'&&<button onClick={()=>setDismissed(ids=>[...ids,prompt.id])}>Fermer</button>}
    {blocked===prompt.id&&<p className="sample-warning">La fenêtre a été bloquée par le navigateur. Autorisez les fenêtres pour cette application puis réessayez.</p>}
  </section>)}</>
}
