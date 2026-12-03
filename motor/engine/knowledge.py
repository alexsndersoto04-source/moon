"""Base de conocimiento persistente del MOTOR (SQLite, stdlib).

Guarda: problemas (con fingerprint único → deduplicación real), intentos
con verificación, estadísticas por solver (aprendizaje de los bandits),
aciertos por tipo de hipótesis de patrón, patrones destilados, heurísticas,
caché LLM y usage. SQLite viene con Python → funciona en Termux sin instalar
nada. Exportación/importación JSON incluida.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS problems(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  fingerprint TEXT UNIQUE NOT NULL,
  domain TEXT NOT NULL,
  difficulty REAL NOT NULL DEFAULT 0.5,
  statement TEXT NOT NULL,
  payload TEXT NOT NULL DEFAULT '{}',
  source TEXT NOT NULL DEFAULT 'generator',
  status TEXT NOT NULL DEFAULT 'new',
  attempts INTEGER NOT NULL DEFAULT 0,
  solved_by TEXT,
  answer TEXT,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_problems_domain ON problems(domain);
CREATE INDEX IF NOT EXISTS idx_problems_status ON problems(status);
CREATE INDEX IF NOT EXISTS idx_problems_diff ON problems(difficulty);

CREATE TABLE IF NOT EXISTS attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  fingerprint TEXT,
  kind TEXT NOT NULL,
  method TEXT NOT NULL,
  statement TEXT,
  answer TEXT,
  verified INTEGER NOT NULL DEFAULT 0,
  correct INTEGER,
  confidence REAL NOT NULL DEFAULT 0.5,
  duration_ms INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_attempts_kind ON attempts(kind);

CREATE TABLE IF NOT EXISTS solvers(
  name TEXT PRIMARY KEY,
  attempts INTEGER NOT NULL DEFAULT 0,
  successes INTEGER NOT NULL DEFAULT 0,
  total_ms INTEGER NOT NULL DEFAULT 0,
  last_success REAL
);

CREATE TABLE IF NOT EXISTS hypotheses(
  kind TEXT PRIMARY KEY,
  wins INTEGER NOT NULL DEFAULT 0,
  losses INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS patterns(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,
  statement TEXT NOT NULL,
  support INTEGER NOT NULL DEFAULT 1,
  wins INTEGER NOT NULL DEFAULT 0,
  losses INTEGER NOT NULL DEFAULT 0,
  confidence REAL NOT NULL DEFAULT 0.5,
  source TEXT NOT NULL DEFAULT 'engine',
  created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS heuristics(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  text TEXT NOT NULL,
  domain TEXT,
  created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_cache(
  hkey TEXT PRIMARY KEY,
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  response TEXT NOT NULL,
  hits INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_usage(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts REAL NOT NULL,
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  role TEXT,
  chars_in INTEGER NOT NULL DEFAULT 0,
  chars_out INTEGER NOT NULL DEFAULT 0,
  cached INTEGER NOT NULL DEFAULT 0,
  ms INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS meta(
  key TEXT PRIMARY KEY,
  value TEXT
);
"""


class Knowledge:
    def __init__(self, db_path: str | Path, *, thread_safe: bool = False):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # thread_safe=True → la conexión puede usarse desde otros hilos
        # (lo usa la UI web con ThreadingHTTPServer + lock global)
        self.conn = sqlite3.connect(str(self.path),
                                    check_same_thread=not thread_safe)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        try:
            self.conn.close()
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ #
    @staticmethod
    def fingerprint(*parts) -> str:
        blob = "|".join(str(p) for p in parts)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:32]

    def now(self) -> float:
        return time.time()

    # ---------------------------- problemas --------------------------- #
    def add_problem(self, fingerprint: str, domain: str, difficulty: float,
                    statement: str, payload: dict, source: str = "generator") -> bool:
        """True si es nuevo (insertado); False si ya existía."""
        now = self.now()
        try:
            self.conn.execute(
                "INSERT INTO problems(fingerprint, domain, difficulty, statement,"
                " payload, source, status, created_at, updated_at)"
                " VALUES(?,?,?,?,?,?, 'new', ?,?)",
                (fingerprint, domain, difficulty, statement,
                 json.dumps(payload, ensure_ascii=False), source, now, now))
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def get_problem(self, fingerprint: str):
        row = self.conn.execute(
            "SELECT * FROM problems WHERE fingerprint=?", (fingerprint,)).fetchone()
        return dict(row) if row else None

    def problems(self, limit: int = 5000, status: str | None = None) -> list[dict]:
        """Filas de problemas como dicts (payload deserializado)."""
        q = "SELECT * FROM problems"
        args: tuple = ()
        if status:
            q += " WHERE status=?"
            args = (status,)
        q += " ORDER BY created_at DESC LIMIT ?"
        args += (limit,)
        out = []
        for r in self.conn.execute(q, args).fetchall():
            d = dict(r)
            try:
                d["payload"] = json.loads(d.get("payload") or "{}")
            except (TypeError, json.JSONDecodeError):
                pass
            out.append(d)
        return out

    def problem_exists(self, fingerprint: str) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM problems WHERE fingerprint=?", (fingerprint,)).fetchone() is not None

    def problems(self, status: str | None = None, domain: str | None = None,
                 dmin: float | None = None, dmax: float | None = None,
                 limit: int = 50) -> list[dict]:
        q = "SELECT * FROM problems WHERE 1=1"
        args: list = []
        if status:
            q += " AND status=?"
            args.append(status)
        if domain:
            q += " AND domain=?"
            args.append(domain)
        if dmin is not None:
            q += " AND difficulty>=?"
            args.append(dmin)
        if dmax is not None:
            q += " AND difficulty<=?"
            args.append(dmax)
        q += " ORDER BY updated_at DESC LIMIT ?"
        args.append(limit)
        return [dict(r) for r in self.conn.execute(q, args)]

    def update_problem(self, fingerprint: str, **fields):
        if not fields:
            return
        keys = ", ".join(f"{k}=?" for k in fields)
        vals = list(fields.values()) + [self.now(), fingerprint]
        self.conn.execute(f"UPDATE problems SET {keys}, updated_at=? WHERE fingerprint=?", vals)
        self.conn.commit()

    def count_problems(self, status: str | None = None) -> int:
        q = "SELECT COUNT(*) c FROM problems"
        args = ()
        if status:
            q += " WHERE status=?"
            args = (status,)
        return self.conn.execute(q, args).fetchone()["c"]

    # ---------------------------- intentos ---------------------------- #
    def record_attempt(self, kind: str, method: str, statement: str = "",
                       answer: str = "", verified: bool = False,
                       correct: bool | None = None, confidence: float = 0.5,
                       duration_ms: int = 0, fingerprint: str | None = None):
        self.conn.execute(
            "INSERT INTO attempts(fingerprint, kind, method, statement, answer,"
            " verified, correct, confidence, duration_ms, created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (fingerprint, kind, method, statement[:2000], str(answer)[:2000],
             int(verified), None if correct is None else int(correct),
             confidence, duration_ms, self.now()))
        self.conn.commit()

    def recent_attempts(self, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM attempts ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def attempt_stats(self) -> dict:
        row = self.conn.execute(
            "SELECT COUNT(*) total,"
            " SUM(CASE WHEN verified THEN 1 ELSE 0 END) verified,"
            " SUM(CASE WHEN correct=1 THEN 1 ELSE 0 END) correct,"
            " SUM(CASE WHEN correct=0 THEN 1 ELSE 0 END) wrong"
            " FROM attempts").fetchone()
        return dict(row)

    # ---------------------------- solvers ----------------------------- #
    def solver_record(self, name: str, success: bool, ms: int = 0):
        self.conn.execute(
            "INSERT INTO solvers(name, attempts, successes, total_ms, last_success)"
            " VALUES(?,1,?,?,?) ON CONFLICT(name) DO UPDATE SET"
            " attempts=attempts+1,"
            " successes=successes+excluded.successes,"
            " total_ms=total_ms+excluded.total_ms,"
            " last_success=CASE WHEN excluded.successes>0 THEN excluded.last_success ELSE last_success END",
            (name, 1 if success else 0, ms, self.now() if success else None))
        self.conn.commit()

    def solver_stats(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM solvers ORDER BY attempts DESC").fetchall()
        return [dict(r) for r in rows]

    # -------------------------- hipótesis ----------------------------- #
    def hypothesis_record(self, kind: str, win: bool):
        col = "wins" if win else "losses"
        self.conn.execute(
            f"INSERT INTO hypotheses(kind, {col}) VALUES(?,1)"
            f" ON CONFLICT(kind) DO UPDATE SET {col}={col}+1", (kind,))
        self.conn.commit()

    def hypothesis_stats(self) -> dict[str, tuple[int, int]]:
        rows = self.conn.execute("SELECT kind, wins, losses FROM hypotheses").fetchall()
        return {r["kind"]: (r["wins"], r["losses"]) for r in rows}

    # ---------------------------- patrones ---------------------------- #
    def pattern_add(self, kind: str, statement: str, source: str = "engine",
                    support: int = 1) -> int:
        cur = self.conn.execute(
            "INSERT INTO patterns(kind, statement, support, source, created_at)"
            " VALUES(?,?,?,?,?)", (kind, statement, support, source, self.now()))
        self.conn.commit()
        return cur.lastrowid

    def patterns_list(self, limit: int = 30) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM patterns ORDER BY confidence DESC, support DESC LIMIT ?",
            (limit,)).fetchall()
        return [dict(r) for r in rows]

    def pattern_record(self, pid: int, win: bool):
        col = "wins" if win else "losses"
        self.conn.execute(
            f"UPDATE patterns SET {col}={col}+1,"
            f" support=support+1,"
            f" confidence=(wins+1.0)/(wins+losses+2.0) WHERE id=?",
            (pid,))
        self.conn.commit()

    # --------------------------- heurísticas -------------------------- #
    def heuristic_add(self, text: str, domain: str | None = None):
        self.conn.execute("INSERT INTO heuristics(text, domain, created_at) VALUES(?,?,?)",
                          (text, domain, self.now()))
        self.conn.commit()

    def heuristics_list(self, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM heuristics ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ---------------------------- caché LLM --------------------------- #
    @staticmethod
    def cache_key(provider: str, model: str, temperature: float, messages) -> str:
        blob = json.dumps([provider, model, temperature, messages],
                          ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def cache_get(self, key: str):
        row = self.conn.execute(
            "SELECT response FROM llm_cache WHERE hkey=?", (key,)).fetchone()
        if row:
            self.conn.execute("UPDATE llm_cache SET hits=hits+1 WHERE hkey=?", (key,))
            self.conn.commit()
            return row["response"]
        return None

    def cache_set(self, key: str, provider: str, model: str, response: str):
        self.conn.execute(
            "INSERT OR REPLACE INTO llm_cache(hkey, provider, model, response, created_at)"
            " VALUES(?,?,?,?,?)", (key, provider, model, response, self.now()))
        self.conn.commit()

    def usage_record(self, provider: str, model: str, role: str,
                     chars_in: int, chars_out: int, cached: bool, ms: int):
        self.conn.execute(
            "INSERT INTO llm_usage(ts, provider, model, role, chars_in, chars_out, cached, ms)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (self.now(), provider, model, role, chars_in, chars_out, int(cached), ms))
        self.conn.commit()

    def usage_stats(self) -> dict:
        row = self.conn.execute(
            "SELECT COUNT(*) calls, SUM(cached) cached_hits,"
            " SUM(chars_in) chars_in, SUM(chars_out) chars_out,"
            " COALESCE(SUM(ms),0) total_ms FROM llm_usage").fetchone()
        return dict(row)

    # ----------------------------- meta ------------------------------- #
    def meta_set(self, key: str, value):
        self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?,?)",
                          (key, json.dumps(value, ensure_ascii=False)))
        self.conn.commit()

    def meta_get(self, key: str, default=None):
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    # ------------------------- export/import -------------------------- #
    def export_json(self) -> str:
        data = {}
        for table in ("problems", "attempts", "solvers", "hypotheses",
                      "patterns", "heuristics", "meta"):
            rows = self.conn.execute(f"SELECT * FROM {table}").fetchall()
            data[table] = [dict(r) for r in rows]
        return json.dumps(data, ensure_ascii=False, indent=1)

    def import_json(self, blob: str, merge: bool = True):
        data = json.loads(blob)
        for table, rows in data.items():
            if table not in ("problems", "attempts", "solvers", "hypotheses",
                             "patterns", "heuristics", "meta"):
                continue
            if not rows:
                continue
            cols = list(rows[0].keys())
            placeholders = ",".join("?" * len(cols))
            coll = " OR REPLACE" if table in ("problems", "solvers", "hypotheses", "meta") else ""
            for row in rows:
                vals = [row.get(c) for c in cols]
                self.conn.execute(
                    f"INSERT{coll} INTO {table}({','.join(cols)}) VALUES({placeholders})", vals)
        self.conn.commit()

    def reset(self):
        for table in ("problems", "attempts", "solvers", "hypotheses",
                      "patterns", "heuristics", "llm_cache", "llm_usage", "meta"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.execute("DELETE FROM sqlite_sequence")
        self.conn.commit()

    # --------------------------- dashboard ---------------------------- #
    def dashboard(self) -> dict:
        counts = {
            "problems_total": self.count_problems(),
            "problems_new": self.count_problems("new"),
            "problems_solved": self.count_problems("solved"),
            "problems_verified": self.count_problems("verified"),
            "problems_failed": self.count_problems("failed"),
            "by_domain": {r["domain"]: r["c"] for r in self.conn.execute(
                "SELECT domain, COUNT(*) c FROM problems GROUP BY domain ORDER BY c DESC")},
            "by_source": {r["source"]: r["c"] for r in self.conn.execute(
                "SELECT source, COUNT(*) c FROM problems GROUP BY source ORDER BY c DESC")},
            "attempts": self.attempt_stats(),
            "solvers": self.solver_stats(),
            "hypotheses": self.hypothesis_stats(),
            "llm": self.usage_stats(),
            "patterns": len(self.patterns_list(1000)),
            "heuristics": len(self.heuristics_list(1000)),
        }
        return counts
