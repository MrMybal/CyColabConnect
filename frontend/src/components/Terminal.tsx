import { FitAddon } from '@xterm/addon-fit'
import { Terminal as XTerm } from '@xterm/xterm'
import '@xterm/xterm/css/xterm.css'
import { RotateCcw, X, Send, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

type Props = { endpoint: string; dark: boolean; onClose: () => void }

/** Interactive Bash on the Colab runtime, through the backend's Jupyter terminal bridge. */
export function TerminalDrawer({ endpoint, dark, onClose }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const [session, setSession] = useState(0)
  const [state, setState] = useState<'connecting' | 'open' | 'closed'>('connecting')
  const [command,setCommand]=useState(''),[interactive,setInteractive]=useState(false)
  const socket=useRef<WebSocket|null>(null),terminal=useRef<XTerm|null>(null),raw=useRef(false),editor=useRef<HTMLTextAreaElement>(null)
  const history=useRef<string[]>([]),historyIndex=useRef(0)
  useEffect(()=>{raw.current=interactive;if(terminal.current){terminal.current.options.disableStdin=!interactive;if(interactive)terminal.current.focus();else editor.current?.focus()}},[interactive])

  useEffect(() => {
    const term = new XTerm({
      fontFamily: "ui-monospace, 'Cascadia Code', Consolas, monospace",
      fontSize: 13,
      cursorBlink: true,
      disableStdin: !raw.current,
      theme: dark
        ? { background: '#0d1014', foreground: '#e3e7ec' }
        : { background: '#fbfcfd', foreground: '#1c2128', cursor: '#1c2128', selectionBackground: '#c8d6e5' },
    })
    const fit = new FitAddon()
    term.loadAddon(fit)
    term.open(host.current!)
    terminal.current=term
    fit.fit()

    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    const ws = new WebSocket(`${proto}://${location.host}/api/runtimes/${encodeURIComponent(endpoint)}/terminal`)
    socket.current=ws
    const sendSize = () => {
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ cols: term.cols, rows: term.rows }))
    }
    setState('connecting')
    ws.onopen = () => {
      sendSize()
      if(raw.current)term.focus();else editor.current?.focus()
    }
    ws.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data)
        if(msg.ready||typeof msg.data==='string')setState('open')
        if (typeof msg.data === 'string') term.write(msg.data)
      } catch {
        /* ignore non-JSON frames */
      }
    }
    ws.onclose = () => {
      setState('closed')
      term.write('\r\n\x1b[90m[session terminée]\x1b[0m\r\n')
    }
    const input = term.onData((data) => {
      if (raw.current && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ data }))
    })
    const resize = term.onResize(sendSize)
    const observer = new ResizeObserver(() => {
      try {
        fit.fit()
      } catch {
        /* element hidden */
      }
    })
    observer.observe(host.current!)

    return () => {
      observer.disconnect()
      input.dispose()
      resize.dispose()
      ws.close()
      socket.current=null;terminal.current=null
      term.dispose()
    }
  }, [endpoint, dark, session])

  const submit=()=>{
    if(state!=='open'||!command.trim()||socket.current?.readyState!==WebSocket.OPEN)return
    socket.current.send(JSON.stringify({data:command+'\r',command:true}))
    history.current.push(command);historyIndex.current=history.current.length;setCommand('');editor.current?.focus()
  }

  return (
    <div className="terminal-drawer">
      <div className="terminal-head">
        <span>Terminal du runtime</span>
        <span className={`status-pill ${state === 'open' ? 'ok' : state === 'connecting' ? 'pending' : 'off'}`}>
          {state === 'open' ? 'connecté' : state === 'connecting' ? 'connexion…' : 'fermé'}
        </span>
        <div className="spacer" />
        <button onClick={()=>setInteractive(value=>!value)} aria-pressed={interactive}>{interactive?'Mode interactif':'Saisie locale'}</button>
        <button title="Interrompre (Ctrl+C)" disabled={state!=='open'} onClick={()=>socket.current?.send(JSON.stringify({data:'\u0003'}))}><Square size={13}/></button>
        <button className="icon" title="Nouvelle session" onClick={() => setSession((s) => s + 1)}>
          <RotateCcw size={14} />
        </button>
        <button className="icon" title="Fermer" onClick={onClose}>
          <X size={14} />
        </button>
      </div>
      <div className="terminal-host" ref={host} />
      {!interactive&&<div className="terminal-command"><span>$</span><textarea ref={editor} rows={1} aria-label="Commande locale du terminal" placeholder="Saisie locale instantanée · Entrée pour envoyer · Maj+Entrée pour une nouvelle ligne" value={command} onChange={e=>setCommand(e.target.value)} onKeyDown={e=>{
        if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();submit()}
        if(e.key==='ArrowUp'&&!command.includes('\n')){e.preventDefault();historyIndex.current=Math.max(0,historyIndex.current-1);setCommand(history.current[historyIndex.current]??'')}
        if(e.key==='ArrowDown'&&!command.includes('\n')){e.preventDefault();historyIndex.current=Math.min(history.current.length,historyIndex.current+1);setCommand(history.current[historyIndex.current]??'')}
      }}/><button onClick={submit} disabled={state!=='open'||!command.trim()}><Send size={14}/></button></div>}
    </div>
  )
}
