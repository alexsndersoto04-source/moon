"""Interfaz web de MOTOR (stdlib http.server, sin dependencias)."""
from .server import run_server  # noqa: F401

__all__ = ["run_server"]
