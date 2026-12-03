"""Interfaz web de MOTOR — stdlib pura (http.server), sin dependencias.

Sirve una SPA de una sola página (HTML/CSS/JS inline, sin CDN) con:
  - Resolver: problemas puntuales con verificación visible
  - Explorar: generación de problemas nuevos por dominio
  - Expedición: campañas de aprendizaje autónomo
  - Asistente: chat con el LLM configurado (con contexto de la base)
  - Base: estadísticas, problemas, exportación JSON
  - Configuración: proveedores LLM (claves enmascaradas) + Supabase opcional

Pensada para Termux / servidor local: escucha en 0.0.0.0.
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from engine import APP_NAME, __version__
from engine.config import Config
from engine.knowledge import Knowledge
from engine.llm import PROVIDERS
from engine.orchestrator import Motor

USER_AGENT = "MOTOR-ui/1.0"


class State:
    """Estado global compartido (un Motor, con lock para hilos)."""

    def __init__(self):
        # RLock: state() se llama con el lock ya tomado desde el handler
        self.lock = threading.RLock()
        self.config = Config()
        self.motor = Motor(self.config, thread_safe=True)

    # ----------------------------- helpers ----------------------------- #
    def provider_view(self, name: str) -> dict:
        info = PROVIDERS.get(name)
        cfg = self.config.provider(name)
        key = cfg.get("api_key") or ""
        return {
            "name": name,
            "label": info.label if info else name,
            "needs_key": info.needs_key if info else True,
            "needs_account": info.needs_account if info else False,
            "key_url": info.key_url if info else "",
            "models": list(info.models) if info else [],
            "has_key": bool(key),
            "key_masked": self.config.mask(key) if key else "",
            "model": cfg.get("model", ""),
            "base_url": cfg.get("base_url", ""),
            "account_id": cfg.get("account_id", ""),
            "enabled": bool(cfg.get("enabled", False)),
            "temperature": cfg.get("temperature", 0.7),
            "max_tokens": cfg.get("max_tokens", 2048),
        }

    def state(self) -> dict:
        with self.lock:
            dash = self.motor.stats()
            sup = self.config.get("supabase") or {}
            return {
                "app": APP_NAME,
                "version": __version__,
                "dashboard": dash,
                "active_provider": self.config.active_provider(),
                "providers": {n: self.provider_view(n) for n in PROVIDERS},
                "engine": {
                    "timeout": self.config.get("engine.timeout", 90),
                    "retries": self.config.get("engine.retries", 3),
                    "llm_cache": self.config.get("engine.llm_cache", True),
                    "temperature": self.config.get("engine.temperature", 0.7),
                    "max_tokens": self.config.get("engine.max_tokens", 2048),
                },
                "ui": {
                    "color": self.config.get("ui.color", True),
                    "show_verification": self.config.get("ui.show_verification", True),
                },
                "supabase": {
                    "enabled": bool(sup.get("enabled", False)),
                    "url": sup.get("url", ""),
                    "table": sup.get("table", "motor_knowledge"),
                    "has_key": bool(sup.get("anon_key")),
                },
            }


STATE: State | None = None


def get_state() -> State:
    global STATE
    if STATE is None:
        STATE = State()
    return STATE


# ---------------------------------------------------------------------- #
#  Supabase sync (opcional, REST)
# ---------------------------------------------------------------------- #

SYNC_SQL = """create table if not exists motor_knowledge (
  fingerprint text primary key,
  domain text,
  statement text,
  difficulty double precision,
  status text,
  answer text,
  payload jsonb,
  source text,
  created_at double precision,
  updated_at double precision
);"""


def supabase_push(kb: Knowledge, cfg: Config) -> dict:
    """Empuja todos los problemas locales a la tabla Supabase (upsert)."""
    sup = cfg.get("supabase") or {}
    url = (sup.get("url") or "").rstrip("/")
    key = sup.get("anon_key") or ""
    table = sup.get("table") or "motor_knowledge"
    if not url or not key:
        raise ValueError("Supabase: faltan url o anon_key en la configuración")
    rows = []
    for p in kb.problems(limit=10000):
        payload = p.get("payload")
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except (TypeError, json.JSONDecodeError):
                payload = {}
        rows.append({
            "fingerprint": p["fingerprint"],
            "domain": p["domain"],
            "statement": p["statement"],
            "difficulty": p["difficulty"],
            "status": p["status"],
            "answer": p.get("answer"),
            "payload": payload or {},
            "source": p.get("source", "generator"),
            "created_at": p.get("created_at"),
            "updated_at": p.get("updated_at"),
        })
    pushed = 0
    endpoint = f"{url}/rest/v1/{table}"
    for i in range(0, len(rows), 100):
        chunk = rows[i:i + 100]
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(chunk).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "User-Agent": USER_AGENT,
                "apikey": key,
                "Authorization": f"Bearer {key}",
                "Prefer": "resolution=merge-duplicates,return=minimal",
            },
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                resp.read()
            pushed += len(chunk)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise ValueError(
                f"Supabase respondió {exc.code}. ¿Creaste la tabla "
                f"'{table}'? Ejecuta este SQL en el SQL Editor:\n{SYNC_SQL}\n"
                f"Detalle: {detail}") from exc
        except urllib.error.URLError as exc:
            raise ValueError(f"Supabase: error de red: {exc.reason}") from exc
    return {"pushed": pushed, "table": table}


# ---------------------------------------------------------------------- #
#  Handler HTTP
# ---------------------------------------------------------------------- #

class Handler(BaseHTTPRequestHandler):
    server_version = f"{APP_NAME}/{__version__}"

    def log_message(self, fmt, *args):  # silenciar logs por defecto
        pass

    # ----------------------------- utilidades --------------------------- #
    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if not length:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}

    # ------------------------------- rutas ------------------------------ #
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._html(INDEX_HTML)
        elif path == "/api/state":
            st = get_state()
            with st.lock:
                self._json(st.state())
        elif path == "/api/problems":
            st = get_state()
            qs = self.path.split("?", 1)[1] if "?" in self.path else ""
            params = dict(kv.split("=", 1) for kv in qs.split("&") if "=" in kv)
            limit = min(500, int(params.get("limit", "100")))
            with st.lock:
                rows = st.motor.knowledge.problems(limit=limit)
            self._json({"problems": rows})
        elif path == "/api/export":
            st = get_state()
            with st.lock:
                blob = st.motor.knowledge.export_json()
            body = blob.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Disposition",
                             'attachment; filename="motor_knowledge.json"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self._json({"error": "no encontrado"}, 404)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        st = get_state()
        body = self._body()
        try:
            with st.lock:
                if path == "/api/solve":
                    text = str(body.get("text", "")).strip()
                    if not text:
                        self._json({"error": "texto vacío"}, 400)
                        return
                    var = body.get("var") or None
                    r = st.motor.solve(text, var=var)
                    self._json(r.to_dict())
                elif path == "/api/explore":
                    n = max(1, min(50, int(body.get("n", 5))))
                    domain = body.get("domain") or None
                    auto = bool(body.get("solve", False))
                    items = st.motor.explore(n, domain=domain, auto_solve=auto)
                    self._json({"items": items})
                elif path == "/api/expedition":
                    iters = max(1, min(300, int(body.get("iters", 25))))
                    use_llm = bool(body.get("use_llm", False))
                    summary = st.motor.expedition(iters, use_llm=use_llm)
                    summary["solvers"] = st.motor.stats()["solvers"]
                    self._json(summary)
                elif path == "/api/ask":
                    question = str(body.get("question", "")).strip()
                    if not question:
                        self._json({"error": "pregunta vacía"}, 400)
                        return
                    resp = st.motor.ask(question, provider=body.get("provider"))
                    self._json(resp)
                elif path == "/api/test-llm":
                    ok, msg = st.motor.test_llm(body.get("provider"))
                    self._json({"ok": ok, "message": msg})
                elif path == "/api/config":
                    self._save_config(body)
                elif path == "/api/sync":
                    result = supabase_push(st.motor.knowledge, st.config)
                    self._json(result)
                else:
                    self._json({"error": "no encontrado"}, 404)
        except ValueError as exc:
            self._json({"error": str(exc)}, 400)
        except Exception as exc:  # noqa: BLE001
            self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)

    def _save_config(self, body: dict):
        st = get_state()
        cfg = st.config
        providers = body.get("providers") or {}
        for name, fields in providers.items():
            if name not in PROVIDERS or not isinstance(fields, dict):
                continue
            updates = {k: v for k, v in fields.items()
                       if k in ("enabled", "model", "base_url", "account_id",
                                "temperature", "max_tokens")}
            key = fields.get("api_key")
            if key is not None and key != "__keep__":
                updates["api_key"] = key.strip()
            if updates:
                cfg.set_provider(name, **updates)
        active = body.get("active_provider")
        if active is not None:
            if active and active not in PROVIDERS:
                raise ValueError(f"Proveedor desconocido: {active}")
            cfg.set_active_provider(active or "")
        sup = body.get("supabase")
        if isinstance(sup, dict):
            cur = dict(cfg.get("supabase") or {})
            for k in ("enabled", "url", "table"):
                if k in sup:
                    cur[k] = sup[k]
            anon = sup.get("anon_key")
            if anon is not None and anon != "__keep__":
                cur["anon_key"] = anon.strip()
            cfg.set("supabase", cur)
        ui = body.get("ui")
        if isinstance(ui, dict):
            for k in ("color", "show_verification"):
                if k in ui:
                    cfg.set(f"ui.{k}", bool(ui[k]))
        engine = body.get("engine")
        if isinstance(engine, dict):
            for k in ("timeout", "retries", "llm_cache", "temperature",
                      "max_tokens"):
                if k in engine:
                    cfg.set(f"engine.{k}", engine[k])
        st.motor.config = cfg          # por si se cambió db_path (no se expone)
        self._json({"ok": True})

    def _html(self, html: str):
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def run_server(port: int = 8080, host: str = "0.0.0.0"):
    global STATE
    if STATE is None:
        STATE = State()
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    print(f"{APP_NAME} v{__version__} — interfaz en http://{host}:{port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nApagando…")
    finally:
        httpd.server_close()


# ---------------------------------------------------------------------- #
#  SPA inline (sin CDN)
# ---------------------------------------------------------------------- #

INDEX_HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MOTOR — motor matemático</title>
<style>
:root{
  --bg:#0d1117; --panel:#161b22; --panel2:#1c2330; --border:#2d3646;
  --text:#e6edf3; --muted:#8b98a9; --accent:#58a6ff; --ok:#3fb950;
  --bad:#f85149; --warn:#d29922; --radius:10px;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
  font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{display:flex;align-items:center;gap:14px;padding:14px 22px;
  background:var(--panel);border-bottom:1px solid var(--border);
  position:sticky;top:0;z-index:5}
header h1{font-size:19px;margin:0;letter-spacing:.5px}
header .ver{color:var(--muted);font-size:12px}
nav{display:flex;gap:6px;flex-wrap:wrap;margin-left:auto}
nav button{background:transparent;border:1px solid transparent;color:var(--muted);
  padding:7px 14px;border-radius:20px;cursor:pointer;font-size:14px}
nav button:hover{color:var(--text)}
nav button.on{background:var(--panel2);border-color:var(--border);color:var(--accent)}
main{max-width:1000px;margin:0 auto;padding:22px}
section{display:none}
section.on{display:block}
.card{background:var(--panel);border:1px solid var(--border);
  border-radius:var(--radius);padding:18px;margin-bottom:16px}
.card h2{margin:0 0 12px;font-size:16px}
textarea,input[type=text],input[type=password],input[type=number],select{
  width:100%;background:var(--panel2);border:1px solid var(--border);
  color:var(--text);border-radius:8px;padding:10px 12px;font-size:15px;
  font-family:inherit}
textarea{min-height:88px;resize:vertical;font-family:ui-monospace,Menlo,Consolas,monospace}
button.primary{background:var(--accent);border:none;color:#04121f;font-weight:600;
  padding:10px 18px;border-radius:8px;cursor:pointer;font-size:15px}
button.primary:disabled{opacity:.5;cursor:wait}
button.ghost{background:transparent;border:1px solid var(--border);color:var(--text);
  padding:8px 14px;border-radius:8px;cursor:pointer}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.grow{flex:1}
.muted{color:var(--muted);font-size:13px}
.result{margin-top:14px;padding:14px;background:var(--panel2);
  border:1px solid var(--border);border-radius:8px;white-space:pre-wrap;
  font-family:ui-monospace,Menlo,Consolas,monospace;font-size:14px}
.badge{display:inline-block;padding:2px 10px;border-radius:12px;font-size:12px;
  font-weight:600}
.badge.ok{background:#12351b;color:var(--ok)}
.badge.bad{background:#3d1214;color:var(--bad)}
.badge.warn{background:#3a2c07;color:var(--warn)}
.badge.info{background:#0d2340;color:var(--accent)}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--border)}
th{color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase}
.stats{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.stat{background:var(--panel2);border:1px solid var(--border);border-radius:8px;
  padding:12px}
.stat b{display:block;font-size:22px}
.stat span{color:var(--muted);font-size:12px}
details{margin:8px 0}
summary{cursor:pointer;color:var(--accent);font-size:14px}
.prov{border:1px solid var(--border);border-radius:8px;padding:12px;margin-bottom:10px;
  background:var(--panel2)}
.prov .head{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.prov label{font-size:13px;color:var(--muted)}
.spin{display:inline-block;width:14px;height:14px;border:2px solid var(--muted);
  border-top-color:var(--accent);border-radius:50%;animation:sp 1s linear infinite;
  vertical-align:-2px}
@keyframes sp{to{transform:rotate(360deg)}}
.chatlog{max-height:420px;overflow-y:auto;display:flex;flex-direction:column;gap:10px}
.msg{padding:10px 14px;border-radius:12px;max-width:85%;white-space:pre-wrap}
.msg.user{background:#0d2340;align-self:flex-end}
.msg.bot{background:var(--panel2);border:1px solid var(--border);align-self:flex-start}
code{background:var(--panel2);padding:1px 6px;border-radius:4px;font-size:13px}
.err{color:var(--bad)}
</style>
</head>
<body>
<header>
  <h1>⚙️ MOTOR</h1>
  <span class="ver" id="ver">…</span>
  <nav id="nav">
    <button data-tab="resolver" class="on">Resolver</button>
    <button data-tab="explorar">Explorar</button>
    <button data-tab="expedicion">Expedición</button>
    <button data-tab="asistente">Asistente</button>
    <button data-tab="base">Base</button>
    <button data-tab="config">Configuración</button>
  </nav>
</header>
<main>

<!-- ======================= RESOLVER ======================= -->
<section id="tab-resolver" class="on">
  <div class="card">
    <h2>Resolver un problema</h2>
    <textarea id="solve-text" placeholder="Escribe el problema…
Ejemplos:
  x^2 - 5x + 6 = 0
  2x + 3y = 12; x - y = 1
  1, 2, 4, 8, 16, ...
  factoriza 360
  sqrt(16) + 2*3^2
  ¿Cuántos números de 3 cifras son pares?"></textarea>
    <div class="row" style="margin-top:10px">
      <label class="muted">variable:</label>
      <input type="text" id="solve-var" style="width:80px" placeholder="x">
      <button class="primary" id="solve-btn">Resolver</button>
    </div>
    <div id="solve-out"></div>
  </div>
</section>

<!-- ======================= EXPLORAR ======================= -->
<section id="tab-explorar">
  <div class="card">
    <h2>Explorar problemas nuevos</h2>
    <div class="row">
      <select id="exp-domain" class="grow"><option value="">todos los dominios</option></select>
      <input type="number" id="exp-n" value="5" min="1" max="50" style="width:80px">
      <label class="row muted"><input type="checkbox" id="exp-solve" checked> auto-resolver</label>
      <button class="primary" id="exp-btn">Explorar</button>
    </div>
    <div id="exp-out"></div>
  </div>
</section>

<!-- ======================= EXPEDICIÓN ======================= -->
<section id="tab-expedicion">
  <div class="card">
    <h2>Expedición de aprendizaje</h2>
    <p class="muted">Campaña autónoma: genera problemas → resuelvo → verifico → aprendo
    (bandits Thompson por dominio y por solver). Sin LLM el motor local resuelve la
    mayoría; con LLM configurado intenta además los problemas verbales.</p>
    <div class="row">
      <label class="muted">iteraciones:</label>
      <input type="number" id="exped-n" value="50" min="1" max="300" style="width:90px">
      <label class="row muted"><input type="checkbox" id="exped-llm"> usar LLM</label>
      <button class="primary" id="exped-btn">Iniciar</button>
    </div>
    <div id="exped-out"></div>
  </div>
</section>

<!-- ======================= ASISTENTE ======================= -->
<section id="tab-asistente">
  <div class="card">
    <h2>Asistente LLM</h2>
    <p class="muted">Chat con el proveedor activo (se configura en la pestaña
    Configuración). El motor le pasa contexto de la base de conocimiento.</p>
    <div class="chatlog" id="chat-log"></div>
    <div class="row" style="margin-top:12px">
      <input type="text" id="chat-input" class="grow"
             placeholder="Escribe tu pregunta… (Enter para enviar)">
      <button class="primary" id="chat-btn">Enviar</button>
    </div>
  </div>
</section>

<!-- ======================= BASE ======================= -->
<section id="tab-base">
  <div class="card">
    <h2>Base de conocimiento</h2>
    <div class="stats" id="base-stats"></div>
  </div>
  <div class="card">
    <h2>Solvers (aprendizaje)</h2>
    <div id="base-solvers"></div>
  </div>
  <div class="card">
    <h2>Problemas recientes</h2>
    <div class="row" style="margin-bottom:10px">
      <button class="ghost" id="base-refresh">Actualizar</button>
      <a class="ghost" href="/api/export" style="text-decoration:none">⬇ Exportar JSON</a>
    </div>
    <div id="base-problems"></div>
  </div>
</section>

<!-- ======================= CONFIG ======================= -->
<section id="tab-config">
  <div class="card">
    <h2>Proveedores LLM</h2>
    <p class="muted">Pega tu API key gratuita y activa un proveedor. Las claves se
    guardan solo en <code>data/config.json</code> (permisos 600) y nunca se
    muestran completas de nuevo.</p>
    <div id="prov-list"></div>
    <div class="row" style="margin-top:8px">
      <label class="muted">activo:</label>
      <select id="active-prov" class="grow"><option value="">(auto)</option></select>
      <button class="ghost" id="test-llm-btn">Probar conexión</button>
    </div>
    <div id="config-out"></div>
  </div>
  <div class="card">
    <h2>Supabase (sync opcional)</h2>
    <p class="muted">Empuja tu base de conocimiento a una tabla
    <code>motor_knowledge</code> de Supabase (upsert por fingerprint).
    Crea la tabla con este SQL en el SQL Editor de Supabase:</p>
    <div class="result" id="sync-sql"></div>
    <div class="row" style="margin-top:10px">
      <label class="row muted"><input type="checkbox" id="sup-enabled"> habilitar sync</label>
      <input type="text" id="sup-url" class="grow" placeholder="https://xxxx.supabase.co">
      <input type="password" id="sup-key" placeholder="anon key" style="width:220px">
      <input type="text" id="sup-table" value="motor_knowledge" style="width:180px">
    </div>
    <div class="row" style="margin-top:10px">
      <button class="primary" id="sync-btn">Sincronizar ahora</button>
      <span id="sync-out" class="muted"></span>
    </div>
  </div>
  <div class="card">
    <h2>Guardar configuración</h2>
    <button class="primary" id="save-config-btn">Guardar todo</button>
  </div>
</section>

</main>
<script>
"use strict";
const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

let STATE = null;

async function api(path, body) {
  const opts = body === undefined
    ? {} : {method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify(body)};
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
  return data;
}

// ---------------------------- navegación ----------------------------
$$("#nav button").forEach(b => b.addEventListener("click", () => {
  $$("#nav button").forEach(x => x.classList.remove("on"));
  $$("main section").forEach(x => x.classList.remove("on"));
  b.classList.add("on");
  $("#tab-" + b.dataset.tab).classList.add("on");
  if (b.dataset.tab === "base") loadBase();
  if (b.dataset.tab === "config") loadConfig();
}));

// ----------------------------- resolver -----------------------------
$("#solve-btn").addEventListener("click", async () => {
  const btn = $("#solve-btn"), out = $("#solve-out");
  const text = $("#solve-text").value.trim();
  if (!text) return;
  btn.disabled = true; btn.innerHTML = '<span class="spin"></span> Resolviendo…';
  out.innerHTML = "";
  try {
    const r = await api("/api/solve", {text, var: $("#solve-var").value || null});
    out.innerHTML = renderResult(r);
  } catch (e) {
    out.innerHTML = `<div class="result err">✗ ${esc(e.message)}</div>`;
  }
  btn.disabled = false; btn.textContent = "Resolver";
});
$("#solve-text").addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") $("#solve-btn").click();
});

function renderResult(r) {
  if (!r.ok) return `<div class="result err">✗ ${esc(r.error || "sin resultado")}</div>`;
  let h = `<div class="result">`;
  h += `<span class="badge info">${esc(r.kind)}</span> `;
  const showV = !STATE || STATE.ui.show_verification;
  if (showV && r.verification && r.verification.ok !== undefined) {
    h += r.verification.ok
      ? `<span class="badge ok">verificado</span> `
      : `<span class="badge warn">sin verificar</span> `;
  }
  h += `<span class="badge info">confianza ${(r.confidence ?? 0).toFixed(2)}</span>`;
  h += `\n\n<b style="font-size:17px">${esc(r.answer)}</b>`;
  if (r.method) h += `\n\n<span class="muted">método: ${esc(r.method)}</span>`;
  if (showV && r.verification && r.verification.checks) {
    h += `\n<span class="muted">comprobaciones: ` +
      r.verification.checks.map(c =>
        (c.exact || c.ok) ? "✓" : "✗" + esc(JSON.stringify(c))).join(" ") + `</span>`;
  }
  h += `\n<span class="muted">${r.ms} ms</span></div>`;
  return h;
}

// ----------------------------- explorar -----------------------------
$("#exp-btn").addEventListener("click", async () => {
  const btn = $("#exp-btn"), out = $("#exp-out");
  btn.disabled = true; btn.innerHTML = '<span class="spin"></span> Generando…';
  out.innerHTML = "";
  try {
    const d = await api("/api/explore", {
      n: parseInt($("#exp-n").value || "5", 10),
      domain: $("#exp-domain").value || null,
      solve: $("#exp-solve").checked});
    out.innerHTML = d.items.map(it => {
      let h = `<div class="result"><span class="badge info">${esc(it.domain)}</span> ` +
        `<span class="badge info">dif ${(it.difficulty ?? 0).toFixed(2)}</span>\n\n` +
        esc(it.statement);
      if (it.solve) {
        h += it.solve.ok
          ? `\n\n<span class="badge ok">→ ${esc(it.solve.answer)}</span> ` +
            `<span class="muted">(${esc(it.solve.method)})</span>`
          : `\n\n<span class="badge bad">sin resolver: ${esc(it.solve.error || "?")}</span>`;
      }
      return h + `</div>`;
    }).join("");
  } catch (e) {
    out.innerHTML = `<div class="result err">✗ ${esc(e.message)}</div>`;
  }
  btn.disabled = false; btn.textContent = "Explorar";
});

// ---------------------------- expedición ----------------------------
$("#exped-btn").addEventListener("click", async () => {
  const btn = $("#exped-btn"), out = $("#exped-out");
  btn.disabled = true; btn.innerHTML = '<span class="spin"></span> Expedición en curso…';
  out.innerHTML = `<div class="result muted">Generando, resolviendo, verificando y
    aprendiendo… (puede tardar unos segundos)</div>`;
  try {
    const s = await api("/api/expedition", {
      iters: parseInt($("#exped-n").value || "50", 10),
      use_llm: $("#exped-llm").checked});
    let h = `<div class="result">`;
    h += `<span class="badge ${s.solved >= s.iterations * 0.95 ? "ok" : "warn"}">` +
      `${s.solved}/${s.iterations} resueltos</span> `;
    h += `<span class="badge info">${s.failed} fallidos</span> `;
    h += `<span class="badge info">${s.evolved} evolucionados</span> `;
    h += `<span class="badge info">${s.novel_generated} nuevos</span>`;
    h += `\n\n<b>Solvers tras la expedición:</b>\n`;
    for (const sv of (s.solvers || []).sort((a, b) => b.attempts - a.attempts)) {
      const acc = sv.attempts ? (100 * sv.successes / sv.attempts).toFixed(1) : "0.0";
      h += `  ${sv.name.padEnd(16)} ${String(sv.successes).padStart(4)}/${String(sv.attempts).padStart(4)}  (${acc}%)\n`;
    }
    if (s.errors && s.errors.length) {
      h += `\n<span class="muted">últimos errores: ` +
        esc(s.errors.slice(-3).join(" | ")) + `</span>`;
    }
    h += `</div>`;
    out.innerHTML = h;
    loadState();
  } catch (e) {
    out.innerHTML = `<div class="result err">✗ ${esc(e.message)}</div>`;
  }
  btn.disabled = false; btn.textContent = "Iniciar";
});

// ----------------------------- asistente -----------------------------
function chatAdd(who, text) {
  const log = $("#chat-log");
  const div = document.createElement("div");
  div.className = "msg " + who;
  div.textContent = text;
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
  return div;
}
async function chatSend() {
  const input = $("#chat-input"), btn = $("#chat-btn");
  const q = input.value.trim();
  if (!q) return;
  input.value = "";
  btn.disabled = true;
  chatAdd("user", q);
  const pending = chatAdd("bot", "…");
  try {
    const r = await api("/api/ask", {question: q});
    pending.textContent = r.text +
      `\n\n(${r.provider} · ${r.model} · ${r.ms} ms${r.cached ? " · caché" : ""})`;
  } catch (e) {
    pending.textContent = "✗ " + e.message;
    pending.style.color = "var(--bad)";
  }
  btn.disabled = false;
  input.focus();
}
$("#chat-btn").addEventListener("click", chatSend);
$("#chat-input").addEventListener("keydown", e => { if (e.key === "Enter") chatSend(); });

// ------------------------------- base --------------------------------
async function loadBase() {
  try {
    const st = await api("/api/state");
    const d = st.dashboard;
    $("#base-stats").innerHTML = [
      ["Problemas", d.problems_total],
      ["Verificados", d.problems_verified],
      ["Resueltos", d.problems_solved],
      ["Nuevos", d.problems_new],
      ["Fallidos", d.problems_failed],
      ["Intentos", d.attempts?.total ?? 0],
      ["Correctos", d.attempts?.correct ?? 0],
      ["LLM llamadas", d.llm?.calls ?? 0],
      ["Patrones", d.patterns ?? 0],
      ["Heurísticas", d.heuristics ?? 0],
    ].map(([k, v]) => `<div class="stat"><b>${esc(v)}</b><span>${esc(k)}</span></div>`).join("");
    $("#base-solvers").innerHTML = `<table><tr><th>solver</th><th>intentos</th><th>éxitos</th><th>precisión</th></tr>` +
      (d.solvers || []).map(s => {
        const acc = s.attempts ? (100 * s.successes / s.attempts).toFixed(1) + "%" : "—";
        return `<tr><td>${esc(s.name)}</td><td>${s.attempts}</td><td>${s.successes}</td><td>${acc}</td></tr>`;
      }).join("") + `</table>`;
    loadProblems();
  } catch (e) {
    $("#base-stats").innerHTML = `<div class="err">${esc(e.message)}</div>`;
  }
}
async function loadProblems() {
  try {
    const d = await api("/api/problems?limit=100");
    $("#base-problems").innerHTML = `<table><tr><th>dominio</th><th>enunciado</th><th>estado</th><th>respuesta</th></tr>` +
      (d.problems || []).map(p => {
        const cls = p.status === "verified" ? "ok" :
                    p.status === "solved" ? "info" :
                    p.status === "failed" ? "bad" : "warn";
        return `<tr><td>${esc(p.domain)}</td><td>${esc((p.statement || "").slice(0, 90))}</td>` +
          `<td><span class="badge ${cls}">${esc(p.status)}</span></td><td>${esc(p.answer || "—")}</td></tr>`;
      }).join("") + `</table>`;
  } catch (e) { /* noop */ }
}
$("#base-refresh").addEventListener("click", loadBase);

// ----------------------------- configuración --------------------------
const SYNC_SQL_TEXT = `create table if not exists motor_knowledge (
  fingerprint text primary key,
  domain text,
  statement text,
  difficulty double precision,
  status text,
  answer text,
  payload jsonb,
  source text,
  created_at double precision,
  updated_at double precision
);`;

async function loadConfig() {
  try {
    const st = await api("/api/state");
    STATE = st;
    const list = $("#prov-list");
    list.innerHTML = "";
    const sel = $("#active-prov");
    sel.innerHTML = `<option value="">(auto)</option>`;
    for (const [name, p] of Object.entries(st.providers)) {
      const div = document.createElement("div");
      div.className = "prov";
      div.innerHTML = `
        <div class="head">
          <label class="row"><input type="checkbox" data-prov="${name}" data-f="enabled"
            ${p.enabled ? "checked" : ""}> <b>${esc(p.label)}</b></label>
          ${p.has_key ? `<span class="badge ok">clave: ${esc(p.key_masked)}</span>`
                      : (p.needs_key ? `<span class="badge warn">sin clave</span>`
                                     : `<span class="badge info">sin clave (local)</span>`)}
          ${p.key_url ? `<a class="muted" href="${esc(p.key_url)}" target="_blank"
            rel="noopener" style="margin-left:auto;font-size:12px">obtener key ↗</a>` : ""}
        </div>
        <div class="row" style="margin-top:8px">
          ${p.needs_key ? `<input type="password" data-prov="${name}" data-f="api_key"
            placeholder="${p.has_key ? "(dejar vacío para mantener)" : "API key"}"
            style="width:260px">` : ""}
          <input type="text" data-prov="${name}" data-f="model" value="${esc(p.model)}"
            placeholder="modelo" class="grow">
          ${p.needs_account ? `<input type="text" data-prov="${name}" data-f="account_id"
            value="${esc(p.account_id)}" placeholder="account_id" style="width:180px">` : ""}
          <input type="text" data-prov="${name}" data-f="base_url" value="${esc(p.base_url)}"
            placeholder="base_url (opcional)" style="width:220px">
        </div>`;
      list.appendChild(div);
      const opt = document.createElement("option");
      opt.value = name; opt.textContent = p.label;
      sel.appendChild(opt);
    }
    sel.value = st.active_provider || "";
    $("#sup-enabled").checked = st.supabase.enabled;
    $("#sup-url").value = st.supabase.url;
    $("#sup-table").value = st.supabase.table;
    $("#sync-sql").textContent = SYNC_SQL_TEXT;
    $("#exp-domain").innerHTML = `<option value="">todos los dominios</option>` +
      Object.keys(st.dashboard.by_domain || {}).map(d =>
        `<option value="${esc(d)}">${esc(d)}</option>`).join("");
  } catch (e) {
    $("#config-out").innerHTML = `<div class="err">${esc(e.message)}</div>`;
  }
}

$("#save-config-btn").addEventListener("click", async () => {
  const btn = $("#save-config-btn"), out = $("#config-out");
  btn.disabled = true;
  out.innerHTML = "";
  try {
    const providers = {};
    $$("[data-prov]").forEach(el => {
      const name = el.dataset.prov, f = el.dataset.f;
      providers[name] = providers[name] || {};
      if (f === "enabled") providers[name].enabled = el.checked;
      else if (f === "api_key") { if (el.value.trim()) providers[name].api_key = el.value.trim(); }
      else if (el.value.trim()) providers[name][f] = el.value.trim();
    });
    const sup = {
      enabled: $("#sup-enabled").checked,
      url: $("#sup-url").value.trim(),
      table: $("#sup-table").value.trim() || "motor_knowledge"};
    const keyField = $("#sup-key");
    if (keyField.value.trim()) sup.anon_key = keyField.value.trim();
    await api("/api/config", {providers, active_provider: $("#active-prov").value, supabase: sup});
    out.innerHTML = `<div class="result"><span class="badge ok">✓ guardado</span></div>`;
    $$("[data-f=api_key]").forEach(el => { el.value = ""; el.placeholder = "(mantener la actual)"; });
    $("#sup-key").value = "";
    loadState();
  } catch (e) {
    out.innerHTML = `<div class="result err">✗ ${esc(e.message)}</div>`;
  }
  btn.disabled = false;
});

$("#test-llm-btn").addEventListener("click", async () => {
  const out = $("#config-out");
  out.innerHTML = `<div class="result muted"><span class="spin"></span> Probando conexión…</div>`;
  try {
    // primero guardar (por si acaba de pegar la clave)
    await $("#save-config-btn").click();
    const r = await api("/api/test-llm", {provider: $("#active-prov").value || null});
    out.innerHTML = `<div class="result"><span class="badge ${r.ok ? "ok" : "bad"}">${r.ok ? "✓" : "✗"}</span> ${esc(r.message)}</div>`;
  } catch (e) {
    out.innerHTML = `<div class="result err">✗ ${esc(e.message)}</div>`;
  }
});

$("#sync-btn").addEventListener("click", async () => {
  const out = $("#sync-out");
  out.innerHTML = `<span class="spin"></span> Sincronizando…`;
  try {
    const r = await api("/api/sync", {});
    out.innerHTML = `<span class="badge ok">✓ ${r.pushed} problemas → ${esc(r.table)}</span>`;
  } catch (e) {
    out.innerHTML = `<span class="err">✗ ${esc(e.message)}</span>`;
  }
});

// ------------------------------- estado -------------------------------
async function loadState() {
  try {
    STATE = await api("/api/state");
    $("#ver").textContent = "v" + STATE.version;
  } catch (e) { /* noop */ }
}
loadState();
loadConfig();
</script>
</body>
</html>
"""
