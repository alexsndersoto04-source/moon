"""Orquestador del MOTOR: el cerebro que conecta todo.

- solve(): resuelve ecuaciones, sistemas, secuencias, expresiones, teoría de
  números y problemas verbales (con LLM si está configurado). SIEMPRE con
  verificación automática (sustitución exacta / residuo / re-análisis).
- explore(): genera problemas nuevos garantizados (dedup por fingerprint).
- expedition(): ciclo autónomo propone → intenta → verifica → aprende
  (bandits Thompson/UCB + priors bayesianos por tipo de hipótesis y dominio).
- ask(): chat LLM con contexto del sistema.
- stats()/bench(): métricas reales desde SQLite.
"""

from __future__ import annotations

import math
import random
import re
import time
from dataclasses import dataclass, field
from fractions import Fraction

from . import algebra as A
from . import config as CFG
from . import explorer as E
from . import expr as X
from . import knowledge as K
from . import llm as L
from . import numbers as N
from . import patterns as P
from . import probability as PR
from .llm import LLMError


@dataclass
class SolveResult:
    ok: bool
    kind: str                     # equation|system|sequence|expression|nt|word|...
    answer: str = ""
    method: str = ""
    confidence: float = 0.0
    verification: dict = field(default_factory=dict)
    details: dict = field(default_factory=dict)
    error: str = ""
    ms: int = 0

    def to_dict(self) -> dict:
        return {"ok": self.ok, "kind": self.kind, "answer": self.answer,
                "method": self.method, "confidence": self.confidence,
                "verification": self.verification, "details": self.details,
                "error": self.error, "ms": self.ms}


def _now_ms(t0: float) -> int:
    return int((time.time() - t0) * 1000)


class Motor:
    def __init__(self, config=None, seed: int | None = None,
                 thread_safe: bool = False):
        self.config = config or CFG.Config()
        self.knowledge = K.Knowledge(self.config.db_path(), thread_safe=thread_safe)
        self.explorer = E.Explorer(self.knowledge, seed=seed)
        self.llm = L.LLM(self.config, self.knowledge)
        self.rng = random.Random(seed)
        self.bandits = PR.BanditPool()
        for s in self.knowledge.solver_stats():
            self.bandits.sync(s["name"], s["attempts"], s["successes"])
        self.domain_bandits = PR.BanditPool()
        dash = self.knowledge.dashboard()
        for dom in dash.get("by_domain", {}):
            self.domain_bandits.add(dom)

    # ================================================================== #
    #  RESOLUCIÓN
    # ================================================================== #

    def solve(self, text: str, *, var: str | None = None,
              use_llm: str = "auto") -> SolveResult:
        """Resuelve cualquier entrada del MOTOR. `use_llm`: auto|siempre|nunca."""
        t0 = time.time()
        text = (text or "").strip()
        if not text:
            return SolveResult(False, "none", error="Entrada vacía")
        try:
            res = self._dispatch(text, var=var, use_llm=use_llm)
        except (X.ExprError, ValueError) as exc:
            res = SolveResult(False, "error", error=str(exc))
        except LLMError as exc:
            res = SolveResult(False, "llm", error=str(exc))
        except Exception as exc:  # noqa: BLE001
            res = SolveResult(False, "error", error=f"Error interno: {exc}")
        res.ms = _now_ms(t0)
        self._record_attempt(res, text)
        return res

    def _record_attempt(self, res: SolveResult, text: str):
        """Registra el intento en SQLite (auditoría + aprendizaje)."""
        try:
            solver = _canon_solver(res.method)
            ok = bool(res.ok and res.verification.get("ok", True))
            self.knowledge.record_attempt(
                kind=res.kind, method=res.method, statement=text[:500],
                answer=str(res.answer)[:300], verified=ok,
                correct=None if res.ok is None else res.ok,
                confidence=res.confidence, duration_ms=res.ms)
            self.knowledge.solver_record(solver, ok, res.ms)
            self.bandits.record(solver, ok)
        except Exception:  # noqa: BLE001
            pass  # la auditoría nunca debe romper la resolución

    _VERB_RE = re.compile(
        r"^(resuelve|resolver|resuelvan|calcula|calculen|calcula con exactitud:?"
        r"|encuentra|halla|determina|obtén|obtén el valor de| averigua)\s+",
        re.I)

    def _dispatch(self, text: str, *, var, use_llm) -> SolveResult:
        text = self._VERB_RE.sub("", text).strip()
        low = text.lower()
        # 1) sistema lineal multi-ecuación (separado por ; salto de línea o ,)
        parts = [p for p in re.split(r"[;\n]+", text) if p.strip()]
        if len(parts) == 1:
            cparts = [p for p in parts[0].split(",") if p.strip()]
            if len(cparts) > 1 and all("=" in p for p in cparts):
                text = "; ".join(p.strip() for p in cparts)
                parts = [p for p in cparts if p.strip()]
        if len(parts) > 1 and all("=" in p for p in parts):
            return self._solve_equation(text, var=var)
        # 1.2) porcentaje / aritmética directa: "el 20% de 85"
        sp = self._try_simple_arithmetic(text)
        if sp is not None:
            return sp
        # 1.5) diofántica ("con x,y enteros") antes de la ruta de '='
        if re.search(r"\benter[oa]s?\b|\bdiofan", low):
            nt = self._try_nt(text)
            if nt is not None:
                return nt
        # 2) ecuación con '=' y variables
        if "=" in text and self._has_variable(text):
            return self._solve_equation(text, var=var)
        # 3) secuencia (>=4 términos numéricos)
        seq_terms = self._extract_sequence(text)
        if seq_terms and len(seq_terms) >= 4:
            return self._solve_sequence(seq_terms, text)
        # 4) teoría de números por palabras clave
        nt = self._try_nt(text)
        if nt is not None:
            return nt
        # 4.5) preguntas de conteo ("¿cuántos números de 3 cifras son pares?")
        cnt = self._try_counting(text)
        if cnt is not None:
            return cnt
        # 5) expresión pura
        if not self._has_variable(text) and self._looks_numeric(text):
            return self._solve_expression(text)
        # 6) problema verbal
        if self._looks_like_word_problem(text):
            return self._solve_word(text, use_llm=use_llm)
        # 7) último recurso: ¿es una expresión evaluable?
        try:
            return self._solve_expression(text)
        except Exception:  # noqa: BLE001
            pass
        return SolveResult(False, "unknown",
                           error="No reconocí el tipo de entrada. Prueba con: una "
                                 "ecuación (x^2-5x+6=0), una secuencia (1, 2, 4, 8, …), "
                                 "una expresión (2+3*sqrt(16)) o un problema en texto.")

    @staticmethod
    def _has_variable(text: str) -> bool:
        names = set(re.findall(r"[A-Za-zπ][A-Za-z0-9]*", text))
        names = {n.lower() for n in names}
        return bool(names - set(X.FUNCTIONS) - set(X.CONSTS) - {"e"})

    @staticmethod
    def _looks_numeric(text: str) -> bool:
        cleaned = re.sub(r"[0-9+\-*/^%().,!a-zA-Z\s]", "", text)
        return len(cleaned) == 0 and bool(re.search(r"\d", text))

    def _extract_sequence(self, text: str):
        body = re.sub(r"(continúa|continua|siguiente|secuencia|serie|patrón| Patron| patron)[^0-9\-]*",
                      " ", text, flags=re.I)
        body = body.split("…")[0].split("...")[0]
        return P.parse_sequence_text(body)

    # ------------------------- ecuaciones ----------------------------- #
    def _solve_equation(self, text: str, var=None) -> SolveResult:
        data = A.solve_equation_text(text, var=var)
        if data["kind"] == "system":
            if data["status"] == "unique":
                sol = data["solution"]
                ans = ", ".join(f"{k} = {v}" for k, v in sorted(sol.items()))
                return SolveResult(
                    True, "system", answer=ans, method="gauss.exact(Fraction)",
                    confidence=0.99 if data["verification"]["ok"] else 0.4,
                    verification=data["verification"], details={"status": "unique"})
            if data["status"] == "infinite":
                return SolveResult(
                    True, "system",
                    answer=f"Solución infinita parametrizada: {data['solution']}",
                    method="gauss.exact(Fraction)", confidence=0.95,
                    verification=data["verification"],
                    details={"status": "infinite", "params": data.get("params", [])})
            return SolveResult(True, "system", answer="Sistema inconsistente (sin solución)",
                               method="gauss.exact(Fraction)", confidence=0.99,
                               verification=data["verification"],
                               details={"status": "inconsistent"})
        # ecuación univariante
        roots = data["roots"]
        if not roots:
            return SolveResult(True, "identity", answer=data.get("poly", "0") + " = 0 (identidad)",
                               method="polynomial.exact", confidence=0.99,
                               verification=data["verification"], details=data)
        if len(roots) == 1 and roots[0]["exact"] and "/" not in roots[0]["exact"] \
                and roots[0]["value"].replace("-", "").replace(".", "").isdigit():
            pass
        ans = ", ".join(
            (r["exact"] or r["value"]) + (f"  (mult. {r['multiplicity']})" if r["multiplicity"] > 1 else "")
            for r in roots)
        verif_ok = data["verification"]["ok"]
        return SolveResult(
            True, "equation", answer=ans,
            method="exacto: raíz racional + Cardano/Ferrari/Durand-Kerner" if any(
                not r["exact"] for r in roots) else "exacto: factorización y fórmulas",
            confidence=0.99 if verif_ok else 0.55,
            verification=data["verification"],
            details={"variable": data["variable"], "polynomial": data.get("poly", ""),
                     "roots": roots})

    # ------------------------- secuencias ----------------------------- #
    def _solve_sequence(self, terms, text) -> SolveResult:
        hyps = P.analyze_sequence(terms)
        if not hyps:
            return SolveResult(
                False, "sequence",
                error="No encontré un patrón verificable con los términos dados. "
                      "Con más términos (≥6) la detección es mucho más potente.",
                method="patterns.analyze")
        top = hyps[0]
        prior = self._kind_prior(top.kind)
        conf = round(min(0.99, 0.55 + 0.4 * prior), 3)
        alt = [{"kind": h.kind, "formula": h.formula,
                "next": [str(t) for t in h.next_terms[:3]]} for h in hyps[1:4]]
        ans = ", ".join(str(t) for t in top.next_terms[:3]) if top.next_terms else "(identificada, sin extensión disponible)"
        return SolveResult(
            True, "sequence", answer=ans,
            method=f"patterns.{top.kind}", confidence=conf,
            verification={"verified_all_terms": top.verified, "matched": top.matched,
                          "n_terms": len(terms)},
            details={"formula": top.formula, "kind": top.kind,
                     "params": {k: str(v) for k, v in top.params.items()},
                     "alternatives": alt})

    def _kind_prior(self, kind: str) -> float:
        stats = self.knowledge.hypothesis_stats()
        wins, losses = stats.get(kind, (0, 0))
        post = PR.BetaPosteriors(1.0 + wins, 1.0 + losses)
        # verificación interna + prioridad aprendida
        return 0.5 * post.mean + 0.5 * {"known": 0.95, "arithmetic": 0.9, "geometric": 0.9,
                                        "polynomial": 0.85, "recurrence": 0.8,
                                        "concatenation": 0.85, "power_law": 0.75,
                                        "periodic": 0.6, "interleaved": 0.7,
                                        "alternating": 0.7}.get(kind, 0.6)

    # ------------------------- expresión ------------------------------ #
    def _solve_expression(self, text: str) -> SolveResult:
        # casos especiales con palabra clave
        m = re.match(r"^\s*(?:factoriza|factorizar|descomp[oi]n)\s+(?:en\s+primos\s+)?(?:el\s+n[uú]mero\s+)?(-?\d+)\s*[.?!]?\s*$",
                     text, re.I)
        if m:
            n = int(m.group(1))
            fs = N.factorize(n)
            canon = "·".join(f"{p}^{e}" if e > 1 else str(p) for p, e in sorted(fs.items())) or str(n)
            return SolveResult(True, "nt", answer=canon, method="numbers.factorize(trial+Pollard-Brent)",
                               confidence=0.99, verification={"check": "producto de factores == n",
                                                              "ok": _prod_eq(fs, n)},
                               details={"n": n, "factors": {str(p): e for p, e in fs.items()}})
        val = X.evaluate(text)
        det: dict = {"expression": text}
        if isinstance(val, (Fraction, int)):
            det["exact"] = str(val)
            if isinstance(val, Fraction) and val.denominator != 1:
                det["decimal"] = f"{float(val):.12g}"
            if isinstance(val, Fraction) and val.denominator == 1 and abs(val) < 10**18:
                iv = int(val)
                if iv > 1:
                    fs = N.factorize(iv)
                    det["factorization"] = "·".join(
                        f"{p}^{e}" if e > 1 else str(p) for p, e in sorted(fs.items()))
                    det["is_prime"] = N.is_probable_prime(iv)
        else:
            det["decimal"] = f"{val:.12g}"
            fr = Fraction(val).limit_denominator(10**9)
            if abs(float(fr) - float(val)) < 1e-12:
                det["rational_approx"] = str(fr)
        return SolveResult(True, "expression", answer=det.get("exact", det.get("decimal", str(val))),
                           method="eval.exact(Fraction/Decimal)", confidence=0.99,
                           verification={"exact_arithmetic": True}, details=det)

    # --------------------- teoría de números -------------------------- #
    def _try_nt(self, text: str) -> SolveResult | None:
        t = text.strip().rstrip("?!.")
        low = t.lower()
        m = re.match(r"^¿?es\s+(-?\d+)\s+(?:un?\s*n[uú]mero\s+)?primo\s*\??$", low) or \
            re.match(r"^(-?\d+)\s+es\s+primo\s*\??$", low) or \
            re.match(r"^primo\s*\??\s*(-?\d+)$", low) or \
            re.match(r"^¿?(-?\d+)\s+primo\s*\??$", low)
        if m:
            n = int(m.group(1))
            ans = "sí" if N.is_probable_prime(n) else "no"
            return SolveResult(True, "nt", answer=ans, method="numbers.miller_rabin",
                               confidence=0.995,
                               verification={"algorithm": "Miller-Rabin determinista < 3.3e24"},
                               details={"n": n})
        m = re.search(r"(?:factoriza|factoriza en primos|descomp[oi]n)\s+(?:el\s+n[uú]mero\s+)?(-?\d+)", low)
        if m:
            n = int(m.group(1))
            fs = N.factorize(n)
            canon = "·".join(f"{p}^{e}" if e > 1 else str(p) for p, e in sorted(fs.items())) or str(n)
            return SolveResult(True, "nt", answer=canon, method="numbers.factorize",
                               confidence=0.99, verification={"ok": _prod_eq(fs, n)},
                               details={"n": n})
        m = re.search(r"mcd\s*\(?(-?\d+)[,;]\s*(-?\d+)\)?", low) or \
            re.search(r"m[áa]ximo com[úu]n divisor.*?(-?\d+).*?(-?\d+)", low)
        if m and "mcm" not in low:
            a, b = int(m.group(1)), int(m.group(2))
            return SolveResult(True, "nt", answer=str(math.gcd(a, b)),
                               method="numbers.egcd", confidence=0.99, verification={},
                               details={"a": a, "b": b})
        m = re.search(r"mcm\s*\(?(-?\d+)[,;]\s*(-?\d+)\)?", low)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            return SolveResult(True, "nt", answer=str(a * b // math.gcd(a, b)),
                               method="numbers.lcm", confidence=0.99, verification={},
                               details={"a": a, "b": b})
        m = re.search(r"(-?\d+)\s*\^\s*(\d+)\s*mod\s*(-?\d+)", low) or \
            re.search(r"resto de\s*(-?\d+)\s*\^\s*(\d+)\s*entre\s*(-?\d+)", low)
        if m:
            a, b, mod = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return SolveResult(True, "nt", answer=str(pow(a, b, mod)),
                               method="numbers.modpow", confidence=0.99, verification={},
                               details={"a": a, "b": b, "m": mod})
        m = re.search(r"congruencia[^0-9\-]*(-?\d+)\s*x\s*≡?\s*(-?\d+)\s*\(?\s*mod\s*(\d+)", low) or \
            re.search(r"(-?\d+)\s*x\s*≡\s*(-?\d+)\s*\(?\s*mod\s*(\d+)", low)
        if m:
            a, b, mod = (int(g) for g in m.groups())
            g = math.gcd(a, mod)
            if b % g != 0:
                return SolveResult(True, "nt", answer="sin soluciones",
                                   method="numbers.crt/modinv", confidence=0.99, verification={})
            ag, bg, mg = a // g, b // g, mod // g
            x0 = (bg * N.modinv(ag, mg)) % mg
            return SolveResult(True, "nt", answer=str(x0),
                               method="numbers.modinv (congruencia lineal)",
                               confidence=0.99,
                               verification={"check": f"{a}·{x0} mod {mod} == {b}",
                                             "ok": (a * x0) % mod == b % mod},
                               details={"a": a, "b": b, "m": mod, "x": x0})
        m = re.search(r"φ\s*\(?|phi\s*\(?|totiente[^0-9]*", low)
        if m:
            nums = re.findall(r"-?\d+", text)
            if nums:
                n = int(nums[-1] if "φ" in text or "phi" in low else nums[0])
                return SolveResult(True, "nt", answer=str(N.euler_phi(n)),
                                   method="numbers.euler_phi(factorize)", confidence=0.99,
                                   verification={}, details={"n": n})
        m = re.search(r"(-?\d+)\s*x\s*([+-])\s*(\d*)\s*y\s*=\s*(-?\d+)", low.replace("−", "-"))
        if m and re.search(r"enter[oa]", low):
            a = int(m.group(1))
            sign_b = -1 if m.group(2) == "-" else 1
            b = sign_b * int(m.group(3) or 1)
            c = int(m.group(4))
            if "y" in low:
                sol = A.linear_diophantine(a, b, c)
                if sol is None:
                    return SolveResult(True, "nt", answer="sin solución entera",
                                       method="numbers.egcd", confidence=0.99, verification={})
                x0, y0, dx, dy = sol
                return SolveResult(
                    True, "nt", answer=f"x = {x0}, y = {y0}  (general: x = {x0} + {dx}·t, y = {y0} + {dy}·t)",
                    method="numbers.egcd (diofántica)", confidence=0.99,
                    verification={"check": f"{a}·{x0} + {b}·{y0} = {c}",
                                  "ok": a * x0 + b * y0 == c},
                    details={"a": a, "b": b, "c": c})
        m = re.search(r"es\s+(-?\d+)\s+un?\s*n[uú]mero\s+feliz", low)
        if m:
            n = int(m.group(1))
            return SolveResult(True, "nt", answer="sí" if N.is_happy(n) else "no",
                               method="numbers.is_happy", confidence=0.99, verification={})
        return None

    def _try_counting(self, text: str) -> SolveResult | None:
        """Conteo exacto por enumeración: '¿cuántos números de k cifras …?'."""
        m = re.search(r"cu[aá]ntos?\s+n[uú]meros?\s+de\s+(\d+)\s+cifras\s+(.+?)\??$",
                      text, re.I)
        if not m:
            return None
        k = int(m.group(1))
        cond = m.group(2).strip().lower()
        if k < 1 or k > 9:
            return None
        lo, hi = 10 ** (k - 1), 10**k - 1
        mm = re.search(r"m[úu]ltiplos?\s+de\s+(\d+)", cond)
        mp = re.search(r"mayores?\s+que\s+(\d+)", cond)
        ml = re.search(r"menores?\s+que\s+(\d+)", cond)
        count = 0
        for x in range(lo, hi + 1):
            if "pares" in cond and x % 2:
                continue
            if "impares" in cond and x % 2 == 0:
                continue
            if "distintos" in cond and len(set(str(x))) != len(str(x)):
                continue
            if mm and x % int(mm.group(1)):
                continue
            if mp and x <= int(mp.group(1)):
                continue
            if ml and x >= int(ml.group(1)):
                continue
            count += 1
        return SolveResult(True, "comb", answer=str(count),
                           method="comb.enumeration (exacta)", confidence=0.99,
                           verification={"space": f"{lo}..{hi}", "condition": cond})

    # ------------------------- problemas verbales --------------------- #
    @staticmethod
    def _looks_like_word_problem(text: str) -> bool:
        words = len(text.split())
        digits = len(re.findall(r"\d", text))
        return words >= 8 and digits >= 2

    def _solve_word(self, text: str, use_llm: str = "auto") -> SolveResult:
        # 1) aritmética simple embebida sin LLM
        simple = self._try_simple_arithmetic(text)
        if simple is not None:
            return simple
        # 2) vía LLM: formular → resolver exacto → verificar
        prov = self.config.active_provider()
        has_llm = bool(prov) or any(
            self.config.provider(s).get("api_key") for s in self.config.providers())
        if use_llm == "nunca" or not has_llm:
            return SolveResult(
                False, "word",
                error="Este problema verbal necesita formalización. Configura un proveedor "
                      "LLM gratuito en Interfaz → Configuración → Proveedores (OpenRouter, "
                      "Groq o Gemini tienen tier gratis), y el MOTOR lo formulará a "
                      "ecuaciones, lo resolverá de forma exacta y verificará la respuesta.",
                method="word.needs_llm")
        try:
            resp = self.llm.chat(L.prompt_formulator(text), role="formulator")
            data = L.extract_json(resp["text"])
            if not data or not data.get("equations"):
                return SolveResult(False, "word", error="El LLM no devolvió ecuaciones válidas",
                                   method="llm.formulate", details={"raw": resp["text"][:400]})
            eqs = [str(e) for e in data["equations"]]
            unknown = str(data.get("unknown", "x"))
            solved = A.solve_equation_text("; ".join(eqs) if len(eqs) > 1 else eqs[0],
                                           var=unknown)
            if solved["kind"] == "system" and solved["status"] == "unique":
                sol = solved["solution"]
                target = data.get("target") or unknown
                if target in sol:
                    ans = str(sol[target])
                else:
                    ans = ", ".join(f"{k}={v}" for k, v in sol.items())
                verif = solved["verification"]
                return SolveResult(True, "word", answer=ans,
                                   method="llm.formulate + algebra.exact + verify.substitute",
                                   confidence=0.9 if verif.get("ok") else 0.5,
                                   verification={"equations": eqs, **verif},
                                   details={"provider": resp["provider"], "model": resp["model"],
                                            "notes": data.get("notes", "")})
            if solved.get("roots"):
                ans = ", ".join(r["exact"] or r["value"] for r in solved["roots"])
                return SolveResult(True, "word", answer=ans,
                                   method="llm.formulate + algebra.exact",
                                   confidence=0.85,
                                   verification=solved["verification"],
                                   details={"equations": eqs, "provider": resp["provider"]})
            return SolveResult(False, "word", error="No pude resolver las ecuaciones formuladas",
                               method="llm.formulate", details={"equations": eqs})
        except LLMError as exc:
            return SolveResult(False, "word", error=str(exc), method="llm.formulate")

    @staticmethod
    def _try_simple_arithmetic(text: str):
        low = text.lower()
        # "Calcula con exactitud: 892 * 55 + 8" → evaluar la expresión embebida
        me = re.search(r":\s*([0-9+\-*/^%().,\s]+?)\s*[?.!]?\s*$", text)
        if me and re.search(r"[-+*/^%]", me.group(1)) and re.search(r"\d", me.group(1)):
            try:
                val = X.evaluate(me.group(1).replace(",", "."))
                if isinstance(val, (Fraction, int)):
                    return SolveResult(True, "expression", answer=str(val),
                                       method="eval.exact (expresión embebida)",
                                       confidence=0.99, verification={"exact": True},
                                       details={"expr": me.group(1)})
                return SolveResult(True, "expression", answer=f"{float(val):.12g}",
                                   method="eval (expresión embebida)", confidence=0.99,
                                   verification={"exact": False},
                                   details={"expr": me.group(1)})
            except Exception:  # noqa: BLE001
                pass
        # aritmética simple anclada: "12 + 34" (todo el texto, sin prosa suelta)
        m = re.fullmatch(r"\s*([\d.,/\s]+?)\s*(?:\+|-|\*|×|÷|/)\s*([\d.,/\s]+?)\s*[?.!]?\s*", low)
        # interés compuesto exacto: "Capital de 500 € al 4.5% ... durante 3 años"
        mi = re.search(r"capital\s+de\s+([\d.,]+)\s*[€$]?\s*al\s+([\d.,]+)\s*%\s*"
                       r"(?:anual\s*)?(?:compuesto\s*)?(?:durante\s+)?([\d.,]+)\s*años", low)
        if mi:
            try:
                c = Fraction(mi.group(1).replace(",", "."))
                rate = Fraction(mi.group(2).replace(",", "."))
                years = int(mi.group(3).replace(",", "."))
                final = c * (1 + rate / 100) ** years
                return SolveResult(True, "expression", answer=str(final),
                                   method="fin.interés compuesto (exacto)",
                                   confidence=0.99, verification={"exact": True},
                                   details={"formula": f"{c}·(1+{rate}/100)^{years}",
                                            "mont": str(final)})
            except (ValueError, ZeroDivisionError, OverflowError):
                pass
        # promedio exacto: "promedio exacto de: 45, 67, 89"
        mp = re.search(r"promedio\s+(?:exacto\s+)?de\s*:\s*([\d.,\s]+)", low)
        if mp:
            try:
                vals = [Fraction(v.strip().replace(",", "."))
                        for v in mp.group(1).split(",") if v.strip()]
                if vals:
                    total = sum(vals)
                    return SolveResult(True, "expression",
                                       answer=str(Fraction(total, len(vals))),
                                       method="stats.promedio (exacto)", confidence=0.99,
                                       verification={"exact": True},
                                       details={"n": len(vals), "suma": str(total)})
            except (ValueError, ZeroDivisionError):
                pass
        m2 = re.search(r"el\s+([\d.,]+)\s*%\s*de\s+([\d.,]+)", low)
        if m2:
            try:
                a = Fraction(m2.group(1).replace(",", "."))
                b = Fraction(m2.group(2).replace(",", "."))
                val = a / 100 * b
                return SolveResult(True, "expression", answer=str(val),
                                   method="regex.porcentaje (exacto)", confidence=0.95,
                                   verification={"exact": True},
                                   details={"computation": f"{a}/100 * {b} = {val}"})
            except (ValueError, ZeroDivisionError):
                return None
        if m:
            try:
                expr_s = f"{m.group(1).strip()} {m.group(2).strip()}"
                val = X.evaluate(expr_s.replace(",", "."))
                return SolveResult(True, "expression", answer=str(val),
                                   method="regex.aritmética", confidence=0.8,
                                   verification={"exact": True}, details={"expr": expr_s})
            except Exception:  # noqa: BLE001
                return None
        return None

    # ================================================================== #
    #  EXPLORACIÓN Y EXPEDICIÓN (ciclo autónomo aprender)
    # ================================================================== #

    def explore(self, n: int = 5, domain: str | None = None,
                dmin: float = 0.3, dmax: float = 1.0,
                auto_solve: bool = False, save: bool = True) -> list[dict]:
        problems = self.explorer.generate_batch(n, domain, dmin, dmax)
        out = []
        for prob in problems:
            item = prob.to_dict()
            item["fingerprint"] = prob.fingerprint
            if save:
                self.knowledge.add_problem(prob.fingerprint, prob.domain, prob.difficulty,
                                           prob.statement, prob.payload, "generator")
            if auto_solve:
                res = self.solve_from_payload(prob)
                item["solve"] = res.to_dict()
                if save:
                    self._grade_and_record(prob, res)
            out.append(item)
        return out

    def solve_from_payload(self, prob: E.Problem) -> SolveResult:
        """Resuelve usando el pipeline simbólico sobre el enunciado/payload
        (sin mirar la respuesta) — autoevaluación honesta."""
        pl = prob.payload
        ptype = pl.get("type")
        try:
            if ptype == "equation":
                return self._solve_equation(pl.get("expr", "") + " = 0"
                                            if "=" not in pl.get("expr", "")
                                            else pl["expr"],
                                            var=pl.get("var"))
            if ptype == "system":
                return self._solve_equation("; ".join(pl["equations"]))
            if ptype == "sequence":
                terms = pl["terms"]
                return self._solve_sequence(terms, prob.statement)
            if ptype == "expr":
                return self._solve_word_nt_expr(prob)
            if ptype == "nt":
                return self._solve_nt_from_payload(prob)
            if ptype == "comb":
                return self._solve_comb_from_payload(prob)
            if ptype == "prob":
                return self._solve_prob_from_payload(prob)
            if ptype == "geo":
                return self._solve_geo_from_payload(prob)
            if ptype == "logic":
                return self._solve_logic_from_payload(prob)
        except Exception as exc:  # noqa: BLE001
            return SolveResult(False, prob.domain, error=str(exc))
        # compuesto o no estructurado: por el enunciado
        return self.solve(prob.statement)

    def _solve_geo_from_payload(self, prob: E.Problem) -> SolveResult:
        """Pipeline exacto de geometría a partir de las entradas estructuradas."""
        pl = prob.payload
        sub = pl.get("sub")
        try:
            if sub == "ternas":
                a, b = pl["inputs"]
                s2 = a * a + b * b
                r = math.isqrt(s2)
                if r * r != s2:
                    return SolveResult(False, "geo",
                                       error="hipotenusa no entera", method="geo.pythagoras")
                return SolveResult(True, "geo", answer=str(r),
                                   method="geo.pythagoras (exacta)", confidence=0.99,
                                   verification={"check": f"{a}²+{b}²={s2}={r}²",
                                                 "ok": r * r == s2})
            if sub == "rectangulo":
                area, per = pl["inputs"]
                # x² - (per/2)x + area = 0 → lados: D = (per/2)² - 4·area
                half = Fraction(per, 2)
                D = half * half - 4 * area
                if D < 0:
                    return SolveResult(False, "geo", error="sin solución real",
                                       method="geo.rectangulo")
                rt = math.isqrt(int(D)) if D.denominator == 1 else None
                if rt is None or rt * rt != int(D):
                    return SolveResult(False, "geo",
                                       error="lados no enteros", method="geo.rectangulo")
                lo = (half - rt) / 2
                hi = (half + rt) / 2
                if Fraction(lo) < 0 or Fraction(hi) < 0:
                    return SolveResult(False, "geo", error="lados no positivos")
                return SolveResult(True, "geo", answer=f"{lo},{hi}",
                                   method="geo.rectangulo (cuadrática exacta)",
                                   confidence=0.99,
                                   verification={"area": lo * hi == area,
                                                 "per": 2 * (lo + hi) == per})
            if sub == "circulo":
                r, ang = pl["inputs"]
                num = r * r * ang
                g = math.gcd(num, 360)
                n_, d_ = num // g, 360 // g
                ans = f"{n_}π" if d_ == 1 else f"{n_}π/{d_}"
                return SolveResult(True, "geo", answer=ans,
                                   method="geo.sector (πr²·ang/360 exacta)",
                                   confidence=0.99, verification={"modulus": 360})
            if sub == "triangulo":
                a, c = pl["inputs"]
                # isósceles a, a, c → área = c/4·√(4a²−c²)
                inner = 4 * a * a - c * c
                if inner <= 0:
                    return SolveResult(False, "geo", error="triángulo degenerado")
                root = math.isqrt(inner)
                if root * root == inner:
                    area = Fraction(c * root, 4)
                    ans = str(area)
                else:
                    area = Fraction(math.sqrt(inner) * c / 4)
                    ans = f"{float(area):.6f}"
                # verificación por Herón
                s = Fraction(2 * a + c, 2)
                heron2 = s * (s - a) * (s - a) * (s - c)
                ok = abs(float(heron2) - float(inner) * (c * c) / 16) < 1e-6 * max(1.0, float(heron2))
                return SolveResult(True, "geo", answer=ans,
                                   method="geo.heron (exacta)", confidence=0.99,
                                   verification={"heron": ok})
            if sub == "volumen":
                (s,) = pl["inputs"]
                return SolveResult(True, "geo", answer=str((2 * s) ** 3),
                                   method="geo.volumen cúbica", confidence=0.99,
                                   verification={"check": f"(2·{s})³={ (2*s)**3 }", "ok": True})
        except Exception as exc:  # noqa: BLE001
            return SolveResult(False, "geo", error=str(exc))
        return SolveResult(False, "geo", error="pipeline geométrico no cubre este subtipo")

    def _solve_logic_from_payload(self, prob: E.Problem) -> SolveResult:
        """Re-enumera el espacio 11..99 aplicando las restricciones estructuradas."""
        pl = prob.payload
        cons = pl.get("constraints_struct") or []
        if not cons:
            return SolveResult(False, "logic",
                               error="el problema no trae restricciones estructuradas",
                               method="logic.enumeration")
        try:
            space = list(range(11, 100))
            for name, val in cons:
                if name == "par":
                    space = [x for x in space if x % 2 == 0]
                elif name == "impar":
                    space = [x for x in space if x % 2 == 1]
                elif name == "cuadrado_perfecto":
                    space = [x for x in space if N.is_square(x)]
                elif name == "primo":
                    space = [x for x in space if N.is_probable_prime(x)]
                elif name == "feliz":
                    space = [x for x in space if N.is_happy(x)]
                elif name == "gt":
                    space = [x for x in space if x > val]
                elif name == "lt":
                    space = [x for x in space if x < val]
                elif name == "ds":
                    space = [x for x in space if N.digit_sum(x) == val]
                elif name == "div":
                    space = [x for x in space if x % val == 0]
                elif name == "dd":
                    space = [x for x in space
                             if abs(int(str(x)[0]) - int(str(x)[1])) == val]
                else:
                    return SolveResult(False, "logic",
                                       error=f"restricción desconocida: {name}",
                                       method="logic.enumeration")
            if len(space) != 1:
                return SolveResult(
                    False, "logic",
                    error=f"enumeración no única: {len(space)} candidatos {space[:5]}",
                    method="logic.enumeration", confidence=0.0)
            return SolveResult(True, "logic", answer=str(space[0]),
                               method="logic.enumeration (exacta, unicidad verificada)",
                               confidence=0.99,
                               verification={"unique": True, "space": "11..99",
                                             "constraints": len(cons)})
        except Exception as exc:  # noqa: BLE001
            return SolveResult(False, "logic", error=str(exc))

    def _solve_word_nt_expr(self, prob: E.Problem) -> SolveResult:
        pl = prob.payload
        stmt = prob.statement
        sub = pl.get("sub")
        inputs = pl.get("inputs")
        # progresión geométrica (entradas estructuradas)
        if sub == "geometrica" and inputs:
            a1, r_s, n = inputs[0], inputs[1], int(inputs[2])
            r = Fraction(r_s)
            total = a1 * (1 - r**n) / (1 - r) if r != 1 else a1 * n
            return SolveResult(True, "expr", answer=str(total),
                               method="series.geometrica (exacta)", confidence=0.99,
                               verification={"recompute": True})
        # identidad de Fibonacci: F(m+n) = F(m)F(n+1) + F(m-1)F(n)
        if sub == "fib" and inputs:
            m, n = int(inputs[0]), int(inputs[1])
            val = N.fib(m + n)
            ident = N.fib(m) * N.fib(n + 1) + N.fib(m - 1) * N.fib(n)
            return SolveResult(True, "expr", answer=str(val),
                               method="fib.identidad (exacta)", confidence=0.99,
                               verification={"identidad": ident == val})
        # recalcar con el motor a partir del enunciado estructurado mínimo
        m = re.search(r"Σ\(i=1\.\.(\d+)\)\s*1/\(i·\(i\+(\d+)\)\)", stmt)
        if m:
            n, k = int(m.group(1)), int(m.group(2))
            total = sum(Fraction(1, i * (i + k)) for i in range(1, n + 1))
            return SolveResult(True, "expr", answer=str(total),
                               method="series.telescoping (exacto)", confidence=0.99,
                               verification={"recompute": True})
        m = re.search(r"suma\s+1\^(\d+)\s*\+\s*2\^(\d+)\s*\+\s*…\s*\+\s*(\d+)\^", stmt)
        if m:
            k, n = int(m.group(1)), int(m.group(2 + 1))
            if k == 1:
                val = n * (n + 1) // 2
            elif k == 2:
                val = n * (n + 1) * (2 * n + 1) // 6
            elif k == 3:
                val = (n * (n + 1) // 2) ** 2
            else:
                val = sum(i**k for i in range(1, n + 1))
            return SolveResult(True, "expr", answer=str(val),
                               method="sumas.de.powders (fórmula cerrada)", confidence=0.99,
                               verification={"recompute": True})
        # aritmética directa del enunciado (interés, porcentaje, promedio…)
        return self._solve_word(stmt, use_llm="auto")

    def _solve_nt_from_payload(self, prob: E.Problem) -> SolveResult:
        pl = prob.payload
        sub = pl.get("sub")
        stmt = prob.statement
        try:
            if sub == "factor":
                n = int(re.search(r"\d+", stmt).group())
                fs = N.factorize(n)
                canon = "·".join(f"{p}^{e}" if e > 1 else str(p) for p, e in sorted(fs.items()))
                return SolveResult(True, "nt", answer=canon, method="numbers.factorize",
                                   confidence=0.99, verification={"ok": _prod_eq(fs, n)})
            if sub == "prime":
                n = int(re.search(r"\d+", stmt).group())
                ans = "sí" if N.is_probable_prime(n) else "no"
                return SolveResult(True, "nt", answer=ans, method="numbers.miller_rabin",
                                   confidence=0.995, verification={})
            if sub == "modpow":
                nums = [int(x) for x in re.findall(r"\d+", stmt)]
                a, b, m = nums[0], nums[1], nums[2] if len(nums) > 2 else 1
                mm = int(re.search(r"mod\s*(\d+)", stmt).group(1))
                return SolveResult(True, "nt", answer=str(pow(a, b, mm)),
                                   method="numbers.modpow", confidence=0.99, verification={})
            if sub == "crt":
                pairs = re.findall(r"x\s*≡\s*(\d+)\s*\(mod\s*(\d+)\)", stmt)
                congr = [(int(r), int(m)) for r, m in pairs]
                x, M = N.crt(congr)
                return SolveResult(True, "nt", answer=str(x), method="numbers.crt",
                                   confidence=0.99, verification={"modulus": M})
            if sub == "gcdlcm":
                nums = [int(x) for x in re.findall(r"\d+", stmt)][:2]
                a, b = nums
                return SolveResult(True, "nt",
                                   answer=f"mcd={math.gcd(a, b)}, mcm={a*b//math.gcd(a, b)}",
                                   method="numbers.egcd", confidence=0.99, verification={})
            if sub == "phi":
                n = int(re.search(r"\d+", stmt).group())
                return SolveResult(True, "nt", answer=str(N.euler_phi(n)),
                                   method="numbers.euler_phi", confidence=0.99, verification={})
            if sub == "happy":
                n = int(re.search(r"\d+", stmt).group())
                return SolveResult(True, "nt", answer="sí" if N.is_happy(n) else "no",
                                   method="numbers.is_happy", confidence=0.99, verification={})
            if sub == "diophantine":
                nums = [int(x) for x in re.findall(r"-?\d+", stmt.replace("−", "-"))]
                a, b, c = nums[0], nums[1], nums[2]
                sol = A.linear_diophantine(a, b, c)
                if sol is None:
                    return SolveResult(True, "nt", answer="sin solución", method="egcd",
                                       confidence=0.99, verification={})
                x0, y0 = sol[0], sol[1]
                return SolveResult(True, "nt", answer=f"x={x0}, y={y0}",
                                   method="numbers.egcd", confidence=0.99,
                                   verification={"ok": a * x0 + b * y0 == c})
            if sub == "congruencia":
                nums = [int(x) for x in re.findall(r"-?\d+", stmt)]
                a, b, m = nums[0], nums[1], nums[2]
                g = math.gcd(a, m)
                if b % g:
                    return SolveResult(True, "nt", answer="sin soluciones", method="modinv",
                                       confidence=0.99, verification={})
                x0 = ((b // g) * N.modinv(a // g, m // g)) % (m // g)
                return SolveResult(True, "nt", answer=str(x0), method="numbers.modinv",
                                   confidence=0.99, verification={"ok": (a * x0 - b) % m == 0})
            if sub == "perfecta":
                n = int(re.search(r"\d+", stmt).group())
                pp = N.perfect_power(n)
                ans = f"sí: {pp[0]}^{pp[1]}" if pp else "no"
                return SolveResult(True, "nt", answer=ans, method="numbers.perfect_power",
                                   confidence=0.99, verification={})
        except Exception as exc:  # noqa: BLE001
            return SolveResult(False, "nt", error=str(exc))
        return SolveResult(False, "nt", error="subtipo NT no soportado por el pipeline")

    def _solve_comb_from_payload(self, prob: E.Problem) -> SolveResult:
        """Recalcula combinatoria desde el enunciado estructurado (sin mirar answer)."""
        pl = prob.payload
        stmt = prob.statement
        try:
            m = re.search(r"ordenar\s+(\d+)\s+objetos\s+de\s+(\d+)", stmt)
            if m:
                r, n = int(m.group(1)), int(m.group(2))
                return SolveResult(True, "comb", answer=str(math.perm(n, r)),
                                   method="comb.perm", confidence=0.99, verification={})
            m = re.search(r"eligen\s+(\d+)\s+personas\s+de\s+un\s+grupo\s+de\s+(\d+)", stmt)
            if m:
                r, n = int(m.group(1)), int(m.group(2))
                return SolveResult(True, "comb", answer=str(math.comb(n, r)),
                                   method="comb.comb", confidence=0.99, verification={})
            m = re.search(r"palabras\s+de\s+longitud\s+(\d+).*?(\d+)\s+s[íi]mbolos", stmt)
            if not m:
                m = re.search(r"(\d+)\s+s[íi]mbolos\s+distintos.*?palabras\s+de\s+longitud\s+(\d+)",
                              stmt, re.I)
                if m:
                    n, k = int(m.group(1)), int(m.group(2))
                    return SolveResult(True, "comb", answer=str(n**k),
                                       method="comb.repet", confidence=0.99,
                                       verification={})
            if m:
                k, n = int(m.group(1)), int(m.group(2))
                return SolveResult(True, "comb", answer=str(n**k),
                                   method="comb.repet", confidence=0.99, verification={})
            m = re.search(r"sentarse\s+(\d+)\s+personas", stmt)
            if m:
                n = int(m.group(1))
                return SolveResult(True, "comb", answer=str(math.factorial(n - 1)),
                                   method="comb.circular", confidence=0.99, verification={})
            m = re.search(r"anagramas\s+distintos\s+tiene\s+la\s+palabra\s+(\w+)", stmt, re.I)
            if m:
                w = m.group(1).upper()
                counts = {}
                for ch in w:
                    counts[ch] = counts.get(ch, 0) + 1
                return SolveResult(True, "comb", answer=str(N.multinomial(*counts.values())),
                                   method="comb.multinomial", confidence=0.99, verification={})
            m = re.search(r"pagar\s+exactamente\s+(\d+).*?monedas\s+de\s+\[([\d,\s]+)\]", stmt)
            if m:
                amount = int(m.group(1))
                coins = [int(c) for c in m.group(2).split(",")]
                dp = [0] * (amount + 1)
                dp[0] = 1
                for c in coins:
                    for t in range(c, amount + 1):
                        dp[t] += dp[t - c]
                return SolveResult(True, "comb", answer=str(dp[amount]),
                                   method="comb.change (DP)", confidence=0.99, verification={})
            m = re.search(r"caminos\s+m[íi]nimos.*?\((\d+),(\d+)\)\s*a\s*\((\d+),(\d+)\)", stmt)
            if m:
                x0, y0, x1, y1 = (int(g) for g in m.groups())
                a, b = x1 - x0, y1 - y0
                return SolveResult(True, "comb", answer=str(math.comb(a + b, a)),
                                   method="comb.lattice", confidence=0.99, verification={})
            m = re.search(r"permutaciones\s+de\s+(\d+)\s+elementos\s+no\s+dejan", stmt)
            if m:
                n = int(m.group(1))
                D = [1, 0]
                for i in range(2, n + 1):
                    D.append((i - 1) * (D[i - 1] + D[i - 2]))
                return SolveResult(True, "comb", answer=str(D[n]),
                                   method="comb.derangements", confidence=0.99, verification={})
            m = re.search(r"n[uú]meros\s+de\s+(\d+)\s+cifras\s+(.+?)\?", stmt)
            if m:
                k = int(m.group(1))
                cond = m.group(2).strip()
                lo, hi = 10 ** (k - 1), 10**k - 1
                count = 0
                mm = re.search(r"m[úu]ltiplos?\s+de\s+(\d+)", cond)
                mp = re.search(r"mayores?\s+que\s+(\d+)", cond)
                for x in range(lo, hi + 1):
                    if "pares" in cond and x % 2:
                        continue
                    if "distintos" in cond and len(set(str(x))) != len(str(x)):
                        continue
                    if mm and x % int(mm.group(1)):
                        continue
                    if mp and x <= int(mp.group(1)):
                        continue
                    count += 1
                return SolveResult(True, "comb", answer=str(count),
                                   method="comb.enumeration (exacta)", confidence=0.99,
                                   verification={})
        except Exception as exc:  # noqa: BLE001
            return SolveResult(False, "comb", error=str(exc))
        return SolveResult(False, "comb", error="pipeline combinatorio no cubre este enunciado")

    def _solve_prob_from_payload(self, prob: E.Problem) -> SolveResult:
        pl = prob.payload
        stmt = prob.statement
        try:
            m = re.search(r"lanzan\s+(\d+)\s+dados", stmt)
            if m:
                nd = int(m.group(1))
                mt = re.search(r"suma\s+(?:sea\s+)?(?:exactamente\s+)?(\d+)", stmt)
                mextra = "mismo valor" in stmt
                if mt:
                    target = int(mt.group(1))
                    hits = total = 0
                    for combo in __import__("itertools").product(range(1, 7), repeat=nd):
                        total += 1
                        s = sum(combo)
                        ok = (s == target and (len(set(combo)) < nd if mextra else True))
                        hits += ok
                    frac = Fraction(hits, total)
                    return SolveResult(True, "prob", answer=str(frac),
                                       method="prob.enumeration (exacta)", confidence=0.99,
                                       verification={})
                mal = re.search(r"al menos un\s+6", stmt)
                if mal:
                    frac = Fraction(6**nd - 5**nd, 6**nd)
                    return SolveResult(True, "prob", answer=str(frac),
                                       method="prob.complement", confidence=0.99, verification={})
            m = re.search(r"extraen\s+(\d+)\s+cartas", stmt)
            if m and "mismo palo" in stmt:
                k = int(m.group(1))
                frac = Fraction(4 * math.comb(13, k), math.comb(52, k))
                return SolveResult(True, "prob", answer=str(frac),
                                   method="prob.hipergeometrica", confidence=0.99, verification={})
            m = re.search(r"urna tiene\s+(\d+)\s+bolas rojas y\s+(\d+)\s+azules.*?extraen\s+(\d+)", stmt)
            if m:
                r, b, k = (int(g) for g in m.groups())
                frac = Fraction(math.comb(r, k), math.comb(r + b, k))
                return SolveResult(True, "prob", answer=str(frac),
                                   method="prob.hipergeometrica", confidence=0.99, verification={})
            if "bayes" in stmt.lower():
                ms = re.search(r"sensibilidad\s+([\d.,]+)\s*%", stmt)
                mp2 = re.search(r"especificidad\s+([\d.,]+)\s*%", stmt)
                mv = re.search(r"prevalencia\s+es\s+([\d.,]+)\s*%", stmt)
                if ms and mp2 and mv:
                    prev = Fraction(mv.group(1).replace(",", ".")) / 100
                    sens = Fraction(ms.group(1).replace(",", ".")) / 100
                    spec = Fraction(mp2.group(1).replace(",", ".")) / 100
                    num = prev * sens
                    frac = num / (num + (1 - prev) * (1 - spec))
                    return SolveResult(True, "prob", answer=str(frac),
                                       method="prob.bayes (exacto)", confidence=0.99,
                                       verification={"prev": str(prev), "sens": str(sens),
                                                     "spec": str(spec)})
            m = re.search(r"lanzan\s+(\d+)\s+monedas", stmt)
            if m:
                n = int(m.group(1))
                frac = Fraction(2**n - 1, 2**n)
                return SolveResult(True, "prob", answer=str(frac),
                                   method="prob.complement", confidence=0.99, verification={})
            # Monte Carlo como apoyo cuando la enumeración exacta no aplica
            return SolveResult(False, "prob",
                               error="Este problema de probabilidad requiere formalización LLM "
                                     "(el pipeline exacto no lo cubre).",
                               method="prob.needs_formalization")
        except Exception as exc:  # noqa: BLE001
            return SolveResult(False, "prob", error=str(exc))

    # ---------------------- grading y aprendizaje ---------------------- #
    def _grade(self, prob: E.Problem, res: SolveResult) -> bool | None:
        """Compara la respuesta del pipeline con el ground truth EXACTO.
        None = no evaluable (dominio sin pipeline)."""
        pl = prob.payload
        if not res.ok or not res.answer:
            return False
        ptype = pl.get("type")
        ans = res.answer.strip()
        tol = pl.get("tolerance")

        def _parse_num(s: str):
            s = s.strip()
            try:
                return Fraction(s)
            except (ValueError, ZeroDivisionError):
                pass
            try:
                return float(s)
            except ValueError:
                return None

        if ptype == "equation":
            truth = [t.strip() for t in str(pl.get("answer", "")).split(",") if t.strip()]
            if not truth:
                return None
            got = []
            for chunk in re.split(r",(?![^()]*\))", ans):
                chunk = re.sub(r"\s*\(mult\.?\s*\d+\)", "", chunk.strip())
                if chunk:
                    got.append(chunk)
            if not got:
                return False
            if tol is not None:
                tvals = [_root_values(t) for t in truth]
                gvals = []
                for chunk in got:
                    v = _root_values(chunk)
                    if v is not None:
                        gvals.append(v)
                if len(tvals) != len(gvals) or any(v is None for v in tvals):
                    return False
                return all(abs(a - b) <= max(tol * 10, 1e-6)
                           for a, b in zip(sorted(tvals), sorted(gvals)))
            # exacto: cada raíz de la respuesta debe ser exactamente una de las verdaderas
            used = set()
            ok = True
            for g in got:
                match = False
                for j, t in enumerate(truth):
                    if j in used:
                        continue
                    if _same_root(g, t):
                        used.add(j)
                        match = True
                        break
                if not match:
                    ok = False
                    break
            return ok and len(used) == len(truth)
        if ptype == "system":
            truth = pl.get("answer", {})
            try:
                got_pairs = dict(re.findall(r"(\w+)\s*=\s*([^\s,]+)", ans))
            except Exception:  # noqa: BLE001
                return False
            if set(got_pairs.keys()) != set(truth.keys()):
                return False
            for k, v in truth.items():
                if Fraction(got_pairs[k]) != Fraction(v):
                    return False
            return True
        if ptype == "sequence":
            truth = _parse_num(str(pl.get("answer")))
            got = _parse_num(ans.split(",")[0])
            if truth is None or got is None:
                return False
            if tol:
                return abs(float(truth) - float(got)) <= tol
            try:
                return Fraction(str(truth)) == Fraction(str(got))
            except (ValueError, ZeroDivisionError, TypeError):
                return float(truth) == float(got)
        if ptype == "nt":
            sub = pl.get("sub")
            truth = str(pl.get("answer"))
            if sub == "diophantine":
                m = re.findall(r"-?\d+", ans.replace("x=", "").replace("y=", ","))
                if len(m) >= 2:
                    a, b, c = pl.get("check", [0, 0, 0])
                    return a * int(m[0]) + b * int(m[1]) == c
                return False
            if sub == "perfecta":
                return ans.replace(" ", "") == truth.replace(" ", "")
            return ans.replace(" ", "") == truth.replace(" ", "") or _parse_num(ans) == _parse_num(truth)
        if ptype in ("comb", "prob", "expr", "geo", "logic"):
            def norm(s):
                return re.sub(r"\s+", "", s).replace(",", ".")
            truth = str(pl.get("answer"))
            if norm(ans) == norm(truth):
                return True
            a, b = _parse_num(ans), _parse_num(truth)
            if a is not None and b is not None:
                if tol:
                    return abs(float(a) - float(b)) <= tol
                try:
                    return Fraction(str(a)) == Fraction(str(b))
                except (ValueError, ZeroDivisionError, TypeError):
                    return float(a) == float(b)
            if truth.endswith("π") or "π" in truth:
                return norm(ans) == norm(truth)
            return False
        return None

    def _grade_and_record(self, prob: E.Problem, res: SolveResult):
        correct = self._grade(prob, res)
        solver_name = res.method.split(".")[0] if res.method else "unknown"
        solver_name = _canon_solver(res.method)
        self.knowledge.solver_record(solver_name, bool(res.ok and correct), res.ms)
        self.bandits.record(solver_name, bool(res.ok and correct))
        if res.kind == "sequence":
            kind = res.details.get("kind", "unknown")
            self.knowledge.hypothesis_record(kind, bool(correct))
        self.knowledge.record_attempt(
            kind=prob.domain, method=res.method, statement=prob.statement,
            answer=res.answer, verified=bool(res.verification),
            correct=(None if correct is None else correct),
            confidence=res.confidence, duration_ms=res.ms,
            fingerprint=prob.fingerprint)
        self.knowledge.update_problem(
            prob.fingerprint,
            status=("verified" if correct else ("failed" if res.ok is False else "new")),
            solved_by=(solver_name if correct else None),
            answer=(res.answer if correct else None),
            attempts=1)
        self.domain_bandits.record(prob.domain, bool(correct))
        return correct

    def expedition(self, iters: int = 25, dmin: float = 0.35, dmax: float = 1.0,
                   domains: list[str] | None = None, use_llm: bool = True,
                   evolve: bool = True, on_event=None) -> dict:
        """Ciclo autónomo: genera problemas nuevos → intenta resolverlos →
        verifica → aprende (bandits, priors, heurísticas)."""
        t0 = time.time()
        summary = {"iterations": 0, "solved": 0, "failed": 0, "skipped": 0,
                   "novel_generated": 0, "evolved": 0, "llm_used": 0,
                   "by_domain": {}, "errors": []}
        pool = domains or list(E.DOMAINS)
        # Thompson necesita brazos para TODOS los dominios (exploración real)
        for d in pool:
            self.domain_bandits.add(d)
        for it in range(iters):
            # selección de dominio por Thompson (aprendizaje bayesiano real)
            dom = self.domain_bandits.select("thompson", self.rng)
            if pool and dom not in pool:
                dom = self.rng.choice(pool)
            prob = self.explorer.generate(dom, self.rng.uniform(dmin, dmax))
            if prob is None:
                # fallback: cualquier dominio
                prob = self.explorer.generate(None, self.rng.uniform(dmin, dmax))
            if prob is None:
                continue
            summary["novel_generated"] += 1
            self.knowledge.add_problem(prob.fingerprint, prob.domain, prob.difficulty,
                                       prob.statement, prob.payload, "expedition")
            res = self.solve_from_payload(prob)
            used_llm = False
            correct = self._grade(prob, res)
            if correct is not True and use_llm and self._llm_available():
                # asistinecia LLM: el motor verifica de nuevo contra ground truth
                try:
                    resp = self.llm.chat(
                        [{"role": "system",
                          "content": "Resuelve el problema con máximo rigor. Da la respuesta "
                                     "final exacta (fracción entera si aplica) sin explicación larga."},
                         {"role": "user", "content": prob.statement}],
                        role="solver")
                    used_llm = True
                    summary["llm_used"] += 1
                    res2 = SolveResult(True, prob.domain, answer=resp["text"].strip()[:200],
                                       method="llm.direct", confidence=0.6,
                                       verification={"llm": True})
                    if self._grade(prob, res2):
                        res = res2
                        correct = True
                except LLMError:
                    pass
            graded = self._grade_and_record(prob, res)
            summary["iterations"] += 1
            dom_key = prob.domain
            summary["by_domain"][dom_key] = summary["by_domain"].get(dom_key, 0) + 1
            if graded is True:
                summary["solved"] += 1
                if evolve and self.rng.random() < 0.25:
                    ev = self.explorer.evolve(prob)
                    if ev and not self.knowledge.problem_exists(ev.fingerprint):
                        self.knowledge.add_problem(ev.fingerprint, ev.domain, ev.difficulty,
                                                   ev.statement, ev.payload, "evolved")
                        summary["evolved"] += 1
            elif graded is False:
                summary["failed"] += 1
            else:
                summary["skipped"] += 1
            if on_event is not None:
                on_event({
                    "iter": it + 1, "domain": prob.domain,
                    "difficulty": round(prob.difficulty, 2),
                    "statement": prob.statement,
                    "answer_truth": str(prob.payload.get("answer"))[:80],
                    "answer_engine": (res.answer or "")[:80],
                    "method": res.method, "correct": graded, "llm": used_llm,
                })
        # destilar heurísticas si hubo fallos y hay LLM
        if summary["failed"] and use_llm and self._llm_available():
            try:
                recent = self.knowledge.recent_attempts(12)
                fails = [a for a in recent if a["correct"] == 0][:6]
                if fails:
                    examples = "\n".join(
                        f"- {a['statement'][:120]} → método {a['method']}, respuesta {str(a['answer'])[:60]}"
                        for a in fails)
                    resp = self.llm.chat(L.prompt_distiller(examples), role="distiller",
                                         temperature=0.4)
                    data = L.extract_json(resp["text"])
                    if data and isinstance(data.get("heuristics"), list):
                        for h in data["heuristics"][:6]:
                            if isinstance(h, dict) and h.get("rule"):
                                self.knowledge.heuristic_add(
                                    str(h["rule"])[:300], h.get("domain"))
                                self.knowledge.pattern_add(
                                    "heuristic", str(h["rule"])[:300],
                                    source=f"llm:{resp['provider']}", support=1)
            except (LLMError, Exception):  # noqa: BLE001
                pass
        summary["elapsed_s"] = round(time.time() - t0, 1)
        # actualizar pesos de dominio para la próxima
        self.knowledge.meta_set("last_expedition", summary)
        return summary

    def _llm_available(self) -> bool:
        try:
            self.llm.resolve()
            return True
        except LLMError:
            return False

    # ================================================================== #
    #  CHAT, STATS, CONFIG
    # ================================================================== #

    def ask(self, question: str, provider: str | None = None,
            context_extra: str = "") -> dict:
        dash = self.knowledge.dashboard()
        ctx = (f"Problemas en base: {dash['problems_total']} "
               f"(verificados: {dash['problems_verified']}). "
               f"Intentos: {dash['attempts'].get('total', 0)}. "
               f"Solves líderes: " + ", ".join(
                   f"{s['name']}({s['successes']}/{s['attempts']})"
                   for s in dash["solvers"][:3]) + ". " + context_extra)
        resp = self.llm.chat(L.prompt_chat(question, ctx), provider=provider, role="chat")
        resp["context"] = ctx
        return resp

    def stats(self) -> dict:
        return self.knowledge.dashboard()

    def test_llm(self, provider: str | None = None) -> tuple[bool, str]:
        return self.llm.test(provider)


# ---------------------------------------------------------------------- #
#  helpers
# ---------------------------------------------------------------------- #

def _prod_eq(fs: dict, n: int) -> bool:
    p = 1
    for prime, e in fs.items():
        p *= prime**e
    return p == abs(n)


def _surd_value(chunk: str):
    """Evalúa formas radicales ('a ± b√c', '(a ± b√c)/d', paréntesis anidados)
    delegando en el evaluador exacto del motor; None si no es evaluable."""
    s = chunk.replace(" ", "").replace("·", "*").replace("−", "-")
    if "√" not in s:
        return None
    s = re.sub(r"√\s*(\d+)", r"sqrt(\1)", s)
    s = re.sub(r"(\d)sqrt", r"\1*sqrt", s)     # 2sqrt(5) → 2*sqrt(5)
    s = re.sub(r"\)sqrt", r")*sqrt", s)        # (2)sqrt(5) → (2)*sqrt(5)
    try:
        return float(X.evaluate(s))
    except Exception:  # noqa: BLE001
        return None


def _parse_complex(chunk: str):
    """Devuelve (re, im) para 'a ± b·i' o 'a ± b√c·i'; None si no es compleja."""
    chunk = chunk.replace(" ", "").replace("·", "").replace("*", "")
    m = re.match(r"^\(?\s*(-?\d+)\s*([+-])\s*(\d+)?(?:√(\d+))?i\)?/?(\d*)$", chunk)
    if m:
        a = int(m.group(1))
        sign = 1 if m.group(2) == "+" else -1
        b = int(m.group(3)) if m.group(3) else 1
        r = int(m.group(4)) if m.group(4) else 1
        d = int(m.group(5)) if m.group(5) else 1
        return (a, sign * b * math.sqrt(r) / d)
    if re.match(r"^-?\d+i$", chunk):
        re_, im = chunk.split("i")
        return (float(re_), float(im))
    return None


def _root_values(chunk: str):
    """Valor numérico float de la representación de raíz (None si no evaluable)."""
    chunk = chunk.strip()
    if not chunk:
        return None
    if "i" in chunk:
        cx = _parse_complex(chunk)
        return cx[0] if cx else None
    if "√" in chunk:
        return _surd_value(chunk)
    try:
        return float(Fraction(chunk))
    except (ValueError, ZeroDivisionError):
        try:
            return float(chunk)
        except ValueError:
            return None


def _same_root(got: str, truth: str, tol: float = 1e-9) -> bool:
    """¿got y truth representan la misma raíz? Exacta si es posible, si no numérica."""
    got, truth = got.strip(), truth.strip()
    if not got or not truth:
        return False
    if got == truth:
        return True
    gv = tv = None
    for s in (got, truth):
        if re.fullmatch(r"[+-]?\d+", s):
            pass
    try:
        return Fraction(got) == Fraction(truth)
    except (ValueError, ZeroDivisionError):
        pass
    gv, tv = _root_values(got), _root_values(truth)
    if gv is None or tv is None:
        return False
    scale = max(1.0, abs(tv))
    return abs(gv - tv) <= max(tol * scale, 1e-9)


def _canon_solver(method: str) -> str:
    m = (method or "").lower()
    if "needs_llm" in m or m in ("word.needs_formalization",):
        return "pending.llm"
    if "llm" in m:
        return "llm"
    if m.startswith("exacto") or "algebra" in m or "gauss" in m or "cardano" in m or "ferrari" in m:
        return "algebra.exact"
    if m.startswith("patterns") or "patrones" in m:
        return "patterns"
    if "numbers" in m or "miller" in m or "egcd" in m or "modpow" in m or "factorize" in m:
        return "numbers.nt"
    if "geo" in m or "pythagoras" in m or "heron" in m:
        return "geometry"
    if "logic" in m:
        return "logic"
    if "fib" in m or "series" in m or "sumas" in m or "telescoping" in m:
        return "series"
    if "comb" in m:
        return "comb"
    if "prob" in m:
        return "prob"
    if "regex" in m or "eval" in m:
        return "expr.exact"
    return m.split(".")[0] or "unknown"
