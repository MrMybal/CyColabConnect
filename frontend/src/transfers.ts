import { useSyncExternalStore } from 'react'
import { api, type Transfer } from './api'

export type UploadJob = Transfer & {file:File;directory:string;received:number;requestId?:string;controller:AbortController;settle:(error?:string)=>void}
let jobs: UploadJob[]=[]
const listeners=new Set<()=>void>()
const emit=()=>{jobs=[...jobs];listeners.forEach(listener=>listener())}
const subscribe=(listener:()=>void)=>{listeners.add(listener);return()=>{listeners.delete(listener)}}
export const useUploadQueue=()=>useSyncExternalStore(subscribe,()=>jobs)
let running=0

function pump(){
  while(running<2){
    const job=jobs.find(item=>item.status==='queued');if(!job)return
    running++;job.status='sending';job.started_at=Date.now()/1000;emit()
    api.uploadFile(job.endpoint,job.directory,job.file,job.requestId,{id:job.id,signal:job.controller.signal,onProgress:received=>{job.received=received;emit()}})
      .then(()=>{job.status='done';job.sent=job.size;job.settle()})
      .catch(cause=>{job.status=job.controller.signal.aborted?'cancelled':'error';job.error=cause.message;job.settle(`/${job.path} · ${cause.message}`)})
      .finally(()=>{job.finished_at=Date.now()/1000;running--;emit();pump()})
  }
}
export async function enqueueFiles(endpoint:string,directory:string,files:File[],requestId?:string){
  const results=files.map(file=>new Promise<string|undefined>(resolve=>{
    const id=crypto.randomUUID().replaceAll('-','')
    jobs.push({id,endpoint,path:directory?`${directory}/${file.name}`:file.name,directory,file,size:file.size,source:requestId?'notebook':'manual',
      started_at:Date.now()/1000,status:'queued',sent:0,received:0,error:null,finished_at:null,requestId,controller:new AbortController(),settle:resolve})
  }))
  emit();pump()
  return (await Promise.all(results)).filter((message):message is string=>Boolean(message))
}
export function cancelJob(job:UploadJob){
  if(job.status==='queued'){job.status='cancelled';job.error='Envoi annulé avant démarrage.';job.finished_at=Date.now()/1000;job.settle(`/${job.path} · Envoi annulé`);emit();return}
  if(job.status==='sending'||job.status==='finishing'){void api.cancelUpload(job.id).catch(()=>{});job.controller.abort()}
}
export function retryJob(job:UploadJob){void enqueueFiles(job.endpoint,job.directory,[job.file],job.requestId)}
export function clearFinishedJobs(){jobs=jobs.filter(job=>['queued','sending','finishing'].includes(job.status));emit()}
