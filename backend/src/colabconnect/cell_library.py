"""Reusable cells kept with the user's application data."""
import json
import threading
from pathlib import Path
from uuid import uuid4

BUILTINS = [
    {"id": "google-drive", "name": "Connecter Google Drive", "description": "Monter Drive dans /content/drive ; autoriser l’accès dans la fenêtre Google.", "cell_type": "code", "source": "from google.colab import drive\ndrive.mount('/content/drive')"},
    {"id": "gpu-info", "name": "Informations GPU", "description": "Modèle, VRAM et processus GPU.", "cell_type": "code", "source": "!nvidia-smi"},
    {"id": "install-packages", "name": "Installer des paquets", "description": "Adapter la liste avant d’exécuter.", "cell_type": "code", "source": "%pip install -q numpy pandas matplotlib"},
    {"id": "upload-files", "name": "Recevoir des fichiers", "description": "Ouvre le sélecteur de fichiers ColabConnect.", "cell_type": "code", "source": "from google.colab import _message\nfiles = _message.blocking_request('colabconnect_upload', {'directory': 'content'}, timeout_sec=3600)\nprint(files)"},
]


class CellLibrary:
    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.RLock()

    def custom(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []

    def list(self):
        with self.lock:
            return [{**item, "builtin": True} for item in BUILTINS] + [{**item, "builtin": False} for item in self.custom()]

    def save(self, fields: dict, item_id=None):
        if not fields.get("name", "").strip() or not fields.get("source", "").strip():
            raise ValueError("Un nom et un contenu sont nécessaires.")
        if fields.get("cell_type", "code") not in ("code", "markdown"):
            raise ValueError("Type de cellule invalide.")
        with self.lock:
            items = self.custom()
            if item_id and not any(item["id"] == item_id for item in items):
                raise FileNotFoundError("Cellule personnelle introuvable.")
            item = {"id": item_id or uuid4().hex, **fields}
            items = [existing for existing in items if existing["id"] != item["id"]] + [item]
            self._write(items)
            return item

    def delete(self, item_id):
        with self.lock:
            items = self.custom()
            if not any(item["id"] == item_id for item in items):
                raise FileNotFoundError("Les exemples intégrés ne peuvent pas être supprimés.")
            self._write([item for item in items if item["id"] != item_id])

    def _write(self, items):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)
