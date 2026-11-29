import { useEffect, useState } from 'react'
import { api, type LibraryCell } from '../api'

export function CellLibraryDialog({notebookId,onInserted,onClose,onError}:{notebookId:string;onInserted:()=>void;onClose:()=>void;onError:(message:string)=>void}){
  const [cells,setCells]=useState<LibraryCell[]>([]),[search,setSearch]=useState(''),[editing,setEditing]=useState<Partial<LibraryCell>|null>(null)
  const load=()=>api.library().then(setCells).catch(e=>onError(e.message))
  useEffect(()=>{void load()},[])
  const save=async()=>{try{if(!editing)return;await api.saveLibraryCell({name:editing.name??'',description:editing.description??'',source:editing.source??'',cell_type:editing.cell_type??'code'},editing.id);setEditing(null);await load()}catch(e){onError((e as Error).message)}}
  return <div className="modal-backdrop"><div className="modal library-modal" role="dialog" aria-modal="true" aria-label="Bibliothèque de cellules">
    <div className="modal-head"><h2>Bibliothèque de cellules</h2><button onClick={onClose}>Fermer</button></div>
    <p className="muted small">Insérez une cellule réutilisable dans ce notebook. Vos cellules personnelles sont conservées sur disque.</p>
    <div className="section-title"><input type="search" placeholder="Rechercher une cellule…" value={search} onChange={e=>setSearch(e.target.value)} /><button onClick={()=>setEditing({name:'',source:'',cell_type:'code',description:''})}>Nouvelle cellule</button></div>
    {editing&&<div className="library-editor"><input aria-label="Nom de la cellule" placeholder="Nom" value={editing.name??''} onChange={e=>setEditing({...editing,name:e.target.value})}/><input placeholder="Description" value={editing.description??''} onChange={e=>setEditing({...editing,description:e.target.value})}/>
      <select value={editing.cell_type??'code'} onChange={e=>setEditing({...editing,cell_type:e.target.value as 'code'|'markdown'})}><option value="code">Code Python</option><option value="markdown">Markdown</option></select>
      <textarea aria-label="Code réutilisable" rows={8} value={editing.source??''} onChange={e=>setEditing({...editing,source:e.target.value})}/><div><button className="primary" onClick={save}>Enregistrer</button> <button onClick={()=>setEditing(null)}>Annuler</button></div></div>}
    <div className="library-list">{cells.filter(cell=>(cell.name+' '+cell.description+' '+cell.source).toLowerCase().includes(search.toLowerCase())).map(cell=><article key={cell.id} className="library-card"><div className="section-title"><h3>{cell.name}</h3><span className="badge">{cell.builtin?'Exemple':'Personnel'}</span></div><p className="muted small">{cell.description}</p><pre>{cell.source}</pre><div className="library-actions"><button className="primary" onClick={async()=>{try{await api.addCell(notebookId,cell.cell_type,undefined,cell.source);onInserted();onClose()}catch(e){onError((e as Error).message)}}}>Insérer dans le notebook</button><button onClick={()=>setEditing({...cell,id:undefined,name:cell.name+' (copie)'})}>Dupliquer</button>{!cell.builtin&&<><button onClick={()=>setEditing(cell)}>Modifier</button><button onClick={async()=>{if(confirm(`Supprimer « ${cell.name} » de la bibliothèque ?`)){try{await api.deleteLibraryCell(cell.id);void load()}catch(e){onError((e as Error).message)}}}}>Supprimer</button></>}</div></article>)}</div>
  </div></div>
}
