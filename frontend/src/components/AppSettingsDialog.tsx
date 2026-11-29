import { Download, ExternalLink, Loader2, RefreshCw, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, type UpdateStatus } from '../api'
import { renderMarkdown } from './Output'

const CHOICES = [0, 15, 30, 60, 120, 240]

type Props = {
  onClose: () => void
  onError: (m: string) => void
  update: UpdateStatus | null
  onUpdateStatus: (s: UpdateStatus) => void
  onOpened: () => void
}

export function AppSettingsDialog({ onClose, onError, update, onUpdateStatus, onOpened }: Props) {
  const [minutes, setMinutes] = useState<number | null>(null)
  const [checking, setChecking] = useState(false)
  const [installing, setInstalling] = useState(false)
  const [bridge, setBridge] = useState<{ url: string; app_id: string; token_file: string | null } | null>(null)

  useEffect(() => {
    api.cyeipInfo().then(setBridge).catch((e) => onError(e.message))
    api
      .appSettings()
      .then((s) => {
        setMinutes(s.auto_stop_minutes)
      })
      .catch((e) => onError(e.message))
  }, [onError])

  const save = async () => {
    try {
      await api.updateAppSettings({ auto_stop_minutes: minutes ?? 0 })
      onClose()
    } catch (e) {
      onError((e as Error).message)
    }
  }

  const check = async () => {
    setChecking(true)
    try {
      onUpdateStatus(await api.checkUpdate())
    } catch (e) {
      onError((e as Error).message)
    } finally {
      setChecking(false)
    }
  }

  const install = async () => {
    setInstalling(true)
    try {
      await api.installUpdate()
      onOpened()
    } catch (e) {
      onError((e as Error).message)
      setInstalling(false)
    }
  }

  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <div className="modal" onMouseDown={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>Paramètres</h2>
          <button className="icon" onClick={onClose}>
            <X size={16} />
          </button>
        </div>
        <div className="form-row">
          <label>Libérer automatiquement les runtimes inactifs</label>
          <div className="accel-grid">
            {CHOICES.map((m) => (
              <button key={m} className={minutes === m ? 'chip active' : 'chip'} onClick={() => setMinutes(m)}>
                {m === 0 ? 'Jamais' : m < 60 ? `${m} min` : `${m / 60} h`}
              </button>
            ))}
          </div>
          <span className="muted small">
            Un runtime est inactif quand aucune cellule, commande, transfert de fichier ni terminal n'est en cours. Seuls les
            runtimes créés par ColabConnect sont concernés ; ceux ouverts dans Colab web ne sont jamais arrêtés. Économise vos
            unités de calcul.
          </span>
        </div>

        <div className="form-row update-section">
          <label>Mises à jour</label>
          <div className="update-line">
            <span>
              Version installée : <b>{update?.current ?? '…'}</b>
              {update?.latest && (
                <>
                  {' '}
                  · dernière : <b>{update.latest}</b>
                </>
              )}
            </span>
            <button onClick={check} disabled={checking}>
              {checking ? <Loader2 size={14} className="spin" /> : <RefreshCw size={14} />} Vérifier
            </button>
          </div>
          {update?.verification_mode === 'github' && <p className="small muted">Mises à jour vérifiées depuis le dépôt GitHub par HTTPS et empreintes SHA-256, sans signature éditeur.</p>}
          {update?.error && <div className="error-box small">{update.error}</div>}
          {update?.install_mode === 'managed' && (
            <button className="primary" onClick={install} disabled={installing}>
              {installing ? <Loader2 size={14} className="spin" /> : <Download size={14} />} Ouvrir CyInstaller
            </button>
          )}
          {update && update.install_mode !== 'managed' && (
            <p className="muted small">
              {update.install_mode === 'git'
                ? 'Compilation de développement : utilisez git pull. Recherches automatiques désactivées.'
                : 'Exécutez le setup officiel CyInstaller dans un dossier vide distinct pour installer ou réparer ColabConnect. Vos données ~/.colabconnect sont conservées.'}
            </p>
          )}
          <span className="muted small">CyInstaller vérifie les versions et leur signature. Sa fenêtre propose la mise à jour ou « Plus tard ». Terminez les exécutions et fermez les terminaux avant l’installation.</span>
          {update?.update_available && (
            <div className="update-box">
              <div className="update-line">
                <b>Nouvelle version {update.latest}</b>
                {update.html_url && (
                  <a className="small" href={update.html_url} target="_blank" rel="noreferrer noopener">
                    Voir sur GitHub <ExternalLink size={11} />
                  </a>
                )}
              </div>
              {update.notes && <div className="markdown small notes" dangerouslySetInnerHTML={{ __html: renderMarkdown(update.notes) }} />}
            </div>
          )}
          {update && !update.update_available && !update.error && update.latest && (
            <span className="muted small">ColabConnect est à jour.</span>
          )}
        </div>

        <div className="form-row">
          <label>Pont CyEIP pour vos applications</label>
          <code>{bridge?.url ?? '…'}</code>
          <span className="muted small">Identité du pont : {bridge?.app_id ?? '…'}. Le compte Google connecté ici fournit les runtimes aux applications autorisées.</span>
          <span className="muted small">Jeton local : {bridge?.token_file ?? 'variable COLABCONNECT_CYEIP_TOKEN'}. Les contrats C++ et l’exemple sont dans integrations/cyeip.</span>
        </div>
        <div className="modal-actions">
          <button onClick={onClose}>Annuler</button>
          <button className="primary" disabled={minutes === null} onClick={save}>
            Enregistrer
          </button>
        </div>
      </div>
    </div>
  )
}
