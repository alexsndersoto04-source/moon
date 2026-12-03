"""Configuración persistente del MOTOR.

- Archivo: <proyecto>/data/config.json (nunca se sube a git).
- Se crea automáticamente desde los valores por defecto en el primer uso.
- Las claves de API viven solo en config.json / variables de entorno
  (MOTOR_API_<PROVEEDOR>). Nunca se imprimen completas en la UI.
"""

from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path

# Raíz del proyecto: carpeta que contiene motor.py
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULTS = {
    "active_provider": "",
    "providers": {
        # Cada proveedor: enabled, api_key, model, base_url (opcional),
        # account_id (cloudflare), temperature, max_tokens
    },
    "engine": {
        "db_path": "data/motor.db",
        "timeout": 90,
        "retries": 3,
        "llm_cache": True,
        "temperature": 0.7,
        "max_tokens": 2048,
        "expedition_default_iters": 25,
        "difficulty_min": 0.35,
        "difficulty_max": 1.0,
    },
    "ui": {
        "color": True,
        "show_verification": True,
    },
    "supabase": {
        "enabled": False,
        "url": "",
        "anon_key": "",
        "table": "motor_knowledge",
    },
}


def _deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class Config:
    """Gestor de configuración con guardado atómico y valores por defecto."""

    def __init__(self, path: str | os.PathLike | None = None):
        self._lock = threading.RLock()
        if path is None:
            path = PROJECT_ROOT / "data" / "config.json"
        self.path = Path(path)
        self.data = copy.deepcopy(DEFAULTS)
        self.load()

    # ------------------------------------------------------------------ #
    def load(self) -> None:
        with self._lock:
            if self.path.exists():
                try:
                    user = json.loads(self.path.read_text(encoding="utf-8"))
                    self.data = _deep_merge(DEFAULTS, user)
                except (json.JSONDecodeError, OSError):
                    # Config corrupta: respaldo y defaults
                    backup = self.path.with_suffix(".corrupt.json")
                    try:
                        self.path.replace(backup)
                    except OSError:
                        pass
                    self.data = copy.deepcopy(DEFAULTS)
            self._apply_env_overrides()
            self.save()

    def _apply_env_overrides(self) -> None:
        """MOTOR_API_GROQ=g...  ->  providers.groq.api_key (sin tocar disco)."""
        for env, val in os.environ.items():
            if env.startswith("MOTOR_API_") and val:
                name = env[len("MOTOR_API_"):].lower()
                prov = self.data["providers"].setdefault(name, {})
                prov["api_key"] = val

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(self.data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(self.path)
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass

    # ------------------------------------------------------------------ #
    def get(self, dotted: str, default=None):
        cur = self.data
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def set(self, dotted: str, value) -> None:
        parts = dotted.split(".")
        cur = self.data
        for part in parts[:-1]:
            cur = cur.setdefault(part, {})
        cur[parts[-1]] = value
        self.save()

    # ------------------------------------------------------------------ #
    def provider(self, name: str) -> dict:
        return self.data["providers"].setdefault(name, {})

    def providers(self) -> dict:
        return self.data["providers"]

    def set_provider(self, name: str, **fields) -> None:
        prov = self.provider(name)
        prov.update(fields)
        self.save()

    def active_provider(self) -> str:
        return self.data.get("active_provider") or ""

    def set_active_provider(self, name: str) -> None:
        self.data["active_provider"] = name
        self.save()

    @staticmethod
    def mask(key: str) -> str:
        if not key:
            return "(sin clave)"
        if len(key) <= 8:
            return key[0] + "•" * (len(key) - 1)
        return f"{key[:4]}••••{key[-4:]}"

    def db_path(self) -> Path:
        p = Path(self.get("engine.db_path", "data/motor.db"))
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
