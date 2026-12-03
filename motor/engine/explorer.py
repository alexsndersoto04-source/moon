"""Explorador de problemas del MOTOR: generación REAL de problemas nuevos.

Cada familia de problemas tiene:
  - sample_params(rng, dificultad): parámetros aleatorios
  - build(params): Problema con enunciado + ground truth EXACTO calculado
    por el propio motor (enumeración, aritmética exacta, factorización...).

La novedad se garantiza con fingerprints canónicos deduplicados contra la
base de conocimiento (SQLite). La evolución muta parámetros de problemas ya
resueltos y recomputa la respuesta exacta → variantes nunca vistas.
"""

from __future__ import annotations

import itertools
import math
import random
from dataclasses import dataclass, field
from fractions import Fraction

from . import algebra as A
from . import expr as X
from . import numbers as N
from . import patterns as P

DOMAINS = [
    "algebra_linear", "algebra_cuadratica", "algebra_cubica", "algebra_cuartica",
    "sistemas", "secuencias", "recurrencias", "series_conocidas",
    "teoria_numeros", "combinatoria", "probabilidad", "geometria",
    "aritmetica", "logica", "avanzado",
]


@dataclass
class Problem:
    domain: str
    statement: str
    payload: dict                 # type + answer + params (ground truth)
    difficulty: float = 0.5
    canonical: str = ""           # forma canónica para fingerprint
    source: str = "generator"

    @property
    def fingerprint(self) -> str:
        from .knowledge import Knowledge
        return Knowledge.fingerprint(self.domain, self.canonical or self.statement)

    def to_dict(self) -> dict:
        return {"domain": self.domain, "statement": self.statement,
                "payload": self.payload, "difficulty": self.difficulty,
                "canonical": self.canonical, "source": self.source}


def _fmt(v) -> str:
    if isinstance(v, Fraction):
        return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"
    if isinstance(v, float):
        return f"{v:.6g}"
    return str(v)


def _fr(x) -> Fraction:
    return Fraction(x) if not isinstance(x, Fraction) else x


# ====================================================================== #
#  1. Álgebra lineal (ecuaciones directas + problemas textuales)
# ====================================================================== #

def _linear_sample(rng, d):
    a = rng.choice([-1, 1]) * rng.randint(2, 5 + int(15 * d))
    b = rng.randint(-20, 20) if d < 0.5 else rng.randint(-200, 200)
    x = Fraction(rng.randint(-12, 12), rng.choice([1, 1, 2, 3]))
    c = a * x + b
    return {"a": a, "b": b, "c": c, "x": x}


def _linear_build(p):
    a, b, c, x = p["a"], p["b"], p["c"], _fr(p["x"])
    stmt = f"Resuelve la ecuación: {a}x + ({b}) = {c}   [x = ?]" if b < 0 else \
           f"Resuelve la ecuación: {a}x + {b} = {c}   [x = ?]"
    return Problem("algebra_linear", stmt,
                   {"type": "equation", "expr": f"{a}x + {b} = {c}",
                    "answer": _fmt(x), "var": "x"},
                   difficulty=0.2 + 0.1 * abs(a) / 20,
                   canonical=f"lin|{a}|{b}|{c}")


def _word_linear_sample(rng, d):
    kind = rng.choice(["edad", "rapidez", "mezcla", "precio"])
    if kind == "edad":
        years = rng.randint(2, 6)
        ratio = rng.randint(2, 4)
        h = rng.randint(years + 3, 30)          # edad actual del hijo (> years)
        f = ratio * (h - years) + years          # edad actual del padre
        total = f + h
        return {"kind": kind, "years": years, "ratio": ratio, "h": h,
                "f": f, "total": total}
    if kind == "rapidez":
        for _ in range(50):
            t1 = Fraction(rng.randint(1, 4), rng.choice([1, 2]))
            t2 = t1 + Fraction(rng.randint(1, 3), 2)
            dist = rng.randint(60, 400) if d < 0.5 else rng.randint(200, 2000)
            if dist - 10 * t2 > 0:
                break
        return {"kind": kind, "dist": dist, "t1": _fmt(t1), "t2": _fmt(t2)}
    if kind == "mezcla":
        for _ in range(50):
            c1 = Fraction(rng.randint(5, 35), 100)
            c2 = Fraction(rng.randint(60, 90), 100)
            target = Fraction(rng.randint(int(c1 * 100) + 10, int(c2 * 100) - 10), 100)
            m2 = rng.randint(2, 10)
            m1 = m2 * (target - c2) / (c1 - target)
            if m1 > 0:
                break
        return {"kind": kind, "c1": c1, "c2": c2, "target": target,
                "m2": m2, "m1": _fmt(m1)}
    # precio
    q = rng.randint(3, 12)
    price = Fraction(rng.randint(100, 900), 10)
    total = q * price
    return {"kind": kind, "q": q, "price": price, "total": total}


def _word_linear_build(p):
    kind = p["kind"]
    if kind == "edad":
        years, ratio, h = p["years"], p["ratio"], p["h"]
        total = p["total"]
        stmt = (f"Hace {years} años, el padre tenía {ratio} veces la edad de su hijo. "
                f"Actualmente la suma de sus edades es {total}. "
                f"¿Cuántos años tiene el hijo hoy?")
        # Ecuación en x (hijo): (total - x) - years = ratio*(x - years)
        expr = f"({total} - x) - {years} = {ratio}·(x - {years})".replace("·", "*")
        return Problem("algebra_linear", stmt,
                       {"type": "equation", "var": "x", "expr": expr, "answer": _fmt(Fraction(h))},
                       difficulty=0.4,
                       canonical=f"word-edad|{years}|{ratio}|{h}|{total}")
    if kind == "rapidez":
        stmt = (f"Un tren recorre {p['dist']} km en dos tramos: el primero en {p['t1']} h y "
                f"el segundo en {p['t2']} h. Si la velocidad del segundo tramo excede en "
                f"10 km/h a la del primero, ¿cuál es la velocidad del primer tramo (km/h)?")
        t1, t2 = _fr(p["t1"]), _fr(p["t2"])
        dist = p["dist"]
        # v1*t1 + (v1+10)*t2 = dist → v1 = (dist - 10*t2)/(t1+t2)
        v1 = (Fraction(dist) - 10 * t2) / (t1 + t2)
        return Problem("algebra_linear", stmt,
                       {"type": "equation", "var": "v",
                        "expr": f"v*{t1} + (v + 10)*{t2} = {dist}", "answer": _fmt(v1)},
                       difficulty=0.45,
                       canonical=f"word-rapidez|{dist}|{p['t1']}|{p['t2']}")
    if kind == "mezcla":
        c1, c2, target, m2 = _fr(p["c1"]), _fr(p["c2"]), _fr(p["target"]), p["m2"]
        m1 = _fr(p["m1"])
        stmt = (f"Se mezclan una solución al {float(c1)*100:.0f}% con {m2} litros de una "
                f"solución al {float(c2)*100:.0f}%. ¿Cuántos litros de la primera se "
                f"necesitan para obtener una mezcla del {float(target)*100:.0f}%?")
        return Problem("algebra_linear", stmt,
                       {"type": "equation", "var": "x",
                        "expr": f"{c1}*x + {c2}*{m2} = {target}*(x + {m2})",
                        "answer": _fmt(m1)},
                       difficulty=0.55,
                       canonical=f"word-mezcla|{c1}|{c2}|{target}|{m2}")
    q, price, total = p["q"], _fr(p["price"]), _fr(p["total"])
    stmt = f"{q} artículos cuestan en total {float(total):.2f} €. ¿Cuánto cuesta cada uno?"
    return Problem("algebra_linear", stmt,
                   {"type": "equation", "var": "x", "expr": f"{q}x = {total}",
                    "answer": _fmt(price)},
                   difficulty=0.25, canonical=f"word-precio|{q}|{price}")


# ====================================================================== #
#  2-4. Polinomios con raíces construidas (cuadrática/cúbica/cuártica)
# ====================================================================== #

def _poly_from_roots_params(rng, d, degree):
    """Raíces racionales (a veces con radicales en cúbica/cuártica) → coeficientes."""
    roots = []
    kind = "rational"
    if degree == 2 and rng.random() < 0.35:
        # raíces irracionales conjugadas p ± q√s
        p = Fraction(rng.randint(-4, 4), rng.choice([1, 2]))
        s = rng.choice([2, 3, 5, 6, 7])
        q = rng.randint(1, 3)
        roots = [(p, s, q)]
        kind = "surd"
    elif degree >= 3:
        n_rat = rng.randint(1, degree - 1) if degree > 2 else 0
        for _ in range(n_rat):
            roots.append((Fraction(rng.randint(-6, 6), rng.choice([1, 1, 2, 3])), None, None))
        if degree == 3 and rng.random() < 0.3:
            # una raíz racional + par conjugado de Cardano aproximado (numérica)
            roots.append((Fraction(rng.randint(-5, 5)), None, None))
            kind = "mixed"
        elif degree == 4 and rng.random() < 0.3:
            roots.append((Fraction(rng.randint(-4, 4)), None, None))
            kind = "mixed"
    if kind != "surd":
        while len(roots) < degree:
            roots.append((Fraction(rng.randint(-8, 8), rng.choice([1, 1, 1, 2, 3])), None, None))
    scale = rng.choice([1, 1, 2, 3])
    return {"degree": degree, "roots": [[_fmt(r[0]), r[1], r[2]] for r in roots],
            "kind": kind, "scale": scale}


def _build_poly_problem(params, domain, stmt_prefix):
    degree = params["degree"]
    scale = params["scale"]
    # construir polinomio mónico con raíces racionales (las irracionales se
    # manejan como pares conjugados a través de factors cuadráticos)
    coeffs = [Fraction(1)]
    root_values = []
    has_surd = False
    for r in params["roots"]:
        val, s, q = r[0], r[1], r[2]
        if s is None:
            fr = Fraction(val)
            coeffs = X.poly_mul(coeffs, [Fraction(-fr), Fraction(1)])
            root_values.append(fr)
        else:
            # par conjugado p ± q√s  →  x² - 2p·x + (p² - q²·s)
            has_surd = True
            p = Fraction(val)
            quad = Fraction(p * p) - Fraction(q * q) * Fraction(s)
            coeffs = X.poly_mul(coeffs, [quad, Fraction(-2 * p), Fraction(1)])
    if scale != 1:
        coeffs = X.poly_scale(coeffs, Fraction(scale))
    expr_str = X.poly_to_str(coeffs) + " = 0"
    if not has_surd:
        exact = ", ".join(_fmt(r) for r in sorted(set(root_values)))
        tol = None
    else:
        roots_num = A.solve_polynomial(coeffs)
        exact = ", ".join(r.display() for r in roots_num)
        tol = 1e-6
    return Problem(domain,
                   f"{stmt_prefix}: {expr_str}",
                   {"type": "equation", "expr": expr_str.replace(" = 0", ""),
                    "var": "x", "answer": exact, "tolerance": tol,
                    "roots_exact": [_fmt(r) for r in root_values]},
                   difficulty=min(1.0, 0.3 + 0.12 * degree + 0.05 * scale),
                   canonical=f"poly{degree}|{X.poly_to_str(coeffs)}")


def _cuadratica_sample(rng, d):
    degree = 2
    return _poly_from_roots_params(rng, d, degree)


def _cuadratica_build(p):
    return _build_poly_problem(p, "algebra_cuadratica", "Resuelve la ecuación cuadrática")


def _cubica_sample(rng, d):
    return _poly_from_roots_params(rng, d, 3)


def _cubica_build(p):
    return _build_poly_problem(p, "algebra_cubica", "Resuelve la ecuación cúbica (todas las raíces)")


def _cuartica_sample(rng, d):
    return _poly_from_roots_params(rng, d, 4)


def _cuartica_build(p):
    return _build_poly_problem(p, "algebra_cuartica", "Resuelve la ecuación de grado 4 (todas las raíces)")


# ====================================================================== #
#  5. Sistemas lineales
# ====================================================================== #

def _system_sample(rng, d):
    nvars = 2 if d < 0.6 or rng.random() < 0.5 else 3
    neq = nvars
    sol = {chr(ord('x') + i): Fraction(rng.randint(-9, 9), rng.choice([1, 1, 2]))
           for i in range(nvars)}
    eqs = []
    used = set()
    while len(eqs) < neq:
        combo = [rng.randint(-4, 4) if d < 0.5 else rng.randint(-9, 9) for _ in range(nvars)]
        key = tuple(combo)
        if key in used or all(c == 0 for c in combo):
            continue
        used.add(key)
        vars_ = [chr(ord('x') + i) for i in range(nvars)]
        rhs = sum(c * sol[v] for c, v in zip(combo, vars_))
        eqs.append({"coef": combo, "vars": vars_, "rhs": _fmt(rhs)})
    return {"eqs": eqs, "sol": {k: _fmt(v) for k, v in sol.items()}, "nvars": nvars}


def _system_build(p):
    eqs = p["eqs"]
    parts = []
    for e in eqs:
        terms = []
        for c, v in zip(e["coef"], e["vars"]):
            if c == 0:
                continue
            if c == 1:
                terms.append(v)
            elif c == -1:
                terms.append(f"-{v}")
            else:
                terms.append(f"{c}{v}")
        lhs = " + ".join(terms).replace("+ -", "- ")
        parts.append(f"{lhs} = {e['rhs']}")
    stmt = "Resuelve el sistema:\n  " + "\n  ".join(parts) + "   [valores de las incógnitas]"
    return Problem("sistemas", stmt,
                   {"type": "system", "equations": parts,
                    "answer": p["sol"]},
                   difficulty=0.35 + 0.15 * (p["nvars"] - 2),
                   canonical="sys|" + "|".join(parts))


# ====================================================================== #
#  6-8. Secuencias
# ====================================================================== #

def _seq_poly_sample(rng, d):
    degree = rng.randint(1, 2 + int(3 * d))
    n_terms = rng.randint(max(6, degree + 3), 10)  # identificable: ≥2 holdout
    coeffs = [rng.randint(-3, 3) if i > 0 else rng.randint(-5, 8) for i in range(degree + 1)]
    if all(c == 0 for c in coeffs):
        coeffs[0] = 1
    scale = rng.choice([1, 1, 2]) if d < 0.6 else rng.choice([1, 2, 3])
    coeffs = [c * scale for c in coeffs]
    terms = []
    for n in range(1, n_terms + 1):
        val = sum(c * n**i for i, c in enumerate(coeffs))
        terms.append(val)
    next_term = sum(c * (n_terms + 1) ** i for i, c in enumerate(coeffs))
    return {"degree": degree, "coeffs": coeffs, "terms": terms,
            "next": next_term, "n_terms": n_terms}


def _seq_poly_build(p):
    terms = ", ".join(str(t) for t in p["terms"])
    stmt = f"Encuentra el patrón y continúa la secuencia: {terms}, …  ¿Cuál es el siguiente término?"
    poly = p["coeffs"]
    poly_str = " + ".join(
        (f"{c}·n^{i}" if i > 1 else (f"{c}·n" if i == 1 else f"{c}"))
        for i, c in enumerate(poly) if c != 0) or "0"
    return Problem("secuencias", stmt,
                   {"type": "sequence", "terms": p["terms"], "answer": str(p["next"]),
                    "formula": f"a(n) = {poly_str}", "kind": "polynomial"},
                   difficulty=0.3 + 0.1 * p["degree"],
                   canonical="seqpoly|" + ",".join(map(str, p["terms"])))


def _seq_rec_sample(rng, d):
    order = rng.randint(2, 2 + int(2 * d))
    n_terms = rng.randint(7, 11)
    init = [rng.randint(-4, 6) for _ in range(order)]
    coef = [rng.randint(-3, 4) for _ in range(order)]
    if all(c == 0 for c in coef):
        coef[0] = 1
    seq = list(init)
    while len(seq) < n_terms:
        nxt = sum(coef[i] * seq[len(seq) - 1 - i] for i in range(order))
        seq.append(nxt)
    nxt = sum(coef[i] * seq[-(i + 1)] for i in range(order))
    return {"order": order, "init": init, "coef": coef, "terms": seq, "next": nxt}


def _seq_rec_build(p):
    terms = ", ".join(str(t) for t in p["terms"])
    stmt = f"Continúa la secuencia (recurrencia lineal oculta): {terms}, …  ¿Siguiente término?"
    formula = "a(n) = " + " + ".join(f"{c}·a(n−{i+1})" for i, c in enumerate(p["coef"]) if c)
    return Problem("recurrencias", stmt,
                   {"type": "sequence", "terms": p["terms"], "answer": str(p["next"]),
                    "formula": formula, "kind": "recurrence", "order": p["order"]},
                   difficulty=0.4 + 0.1 * p["order"],
                   canonical="seqrec|" + ",".join(map(str, p["terms"])))


def _seq_known_sample(rng, d):
    pool = [s for s in P.KNOWN_SEQUENCES if len(s["terms"]) >= 8]
    seq = rng.choice(pool)
    n_terms = min(rng.randint(6, 10), len(seq["terms"]))
    terms = seq["terms"][:n_terms]
    nxt = seq["terms"][n_terms] if n_terms < len(seq["terms"]) else None
    return {"oeis": seq["id"], "name": seq["name"], "terms": terms, "next": nxt}


def _seq_known_build(p):
    if p["next"] is None:
        return None
    terms = ", ".join(str(t) for t in p["terms"])
    stmt = f"Identifica la secuencia y da el siguiente término: {terms}, …"
    return Problem("series_conocidas", stmt,
                   {"type": "sequence", "terms": p["terms"], "answer": str(p["next"]),
                    "kind": "known", "oeis": p["oeis"], "name": p["name"]},
                   difficulty=0.3,
                   canonical=f"seqknown|{p['oeis']}|{','.join(map(str, p['terms']))}")


# ====================================================================== #
#  9. Teoría de números
# ====================================================================== #

def _nt_sample(rng, d):
    kind = rng.choice(["factorizar", "primo", "modpow", "crt", "diophantine",
                       "gcdlcm", "phi", "digital"])
    size = 10 ** (2 + int(4 * d))
    if kind == "factorizar":
        base = rng.randint(2, 9)
        n = base ** rng.randint(2, 3 + int(2 * d))
        if rng.random() < 0.5:
            n = n * rng.randint(11, 97)
        return {"kind": kind, "n": n}
    if kind == "primo":
        if rng.random() < 0.5:
            n = N.next_prime(rng.randint(1000, size))
            return {"kind": kind, "n": n, "answer": "sí"}
        n = rng.randint(1000, size)
        while N.is_probable_prime(n):
            n += 2
        return {"kind": kind, "n": n, "answer": "no"}
    if kind == "modpow":
        a = rng.randint(3, 999)
        b = rng.randint(50, 500 + int(2000 * d))
        m = rng.randint(101, 9999)
        return {"kind": kind, "a": a, "b": b, "m": m}
    if kind == "crt":
        k = rng.randint(2, 3)
        mods, rems = [], []
        prod = 1
        for _ in range(k):
            md = rng.choice([7, 9, 11, 13, 16, 25, 27, 8, 5])
            if any(md == x for x in mods):
                continue
            mods.append(md)
            rems.append(rng.randint(0, md - 1))
            prod *= md
        return {"kind": kind, "mods": mods, "rems": rems}
    if kind == "diophantine":
        a = rng.randint(2, 30)
        b = rng.randint(2, 30)
        g = math.gcd(a, b)
        x, y = N.egcd(a, b)[1], N.egcd(a, b)[2]
        t = rng.randint(-6, 6)
        c = a * (x + (b // g) * t) + b * (y - (a // g) * t)
        return {"kind": kind, "a": a, "b": b, "c": c}
    if kind == "gcdlcm":
        a = rng.randint(12, 400)
        b = rng.randint(12, 400)
        return {"kind": kind, "a": a, "b": b}
    if kind == "phi":
        n = rng.randint(50, 10 ** (2 + int(3 * d)))
        return {"kind": kind, "n": n}
    # digital
    n = rng.randint(10 ** 5, 10 ** (6 + int(3 * d)))
    return {"kind": kind, "n": n}


def _nt_build(p):
    kind = p["kind"]
    if kind == "factorizar":
        n = p["n"]
        fs = N.factorize(n)
        canon = "*".join(f"{pr}^{e}" if e > 1 else str(pr) for pr, e in sorted(fs.items()))
        stmt = f"Factoriza en primos: {n}"
        return Problem("teoria_numeros", stmt,
                       {"type": "nt", "sub": "factor", "answer": canon},
                       difficulty=0.35 + 0.1 * (n.bit_length() / 40),
                       canonical=f"nt-fact|{n}")
    if kind == "primo":
        n = p["n"]
        stmt = f"¿Es {n} un número primo? (responde sí o no)"
        return Problem("teoria_numeros", stmt,
                       {"type": "nt", "sub": "prime", "answer": p["answer"]},
                       difficulty=0.3, canonical=f"nt-prime|{n}")
    if kind == "modpow":
        a, b, m = p["a"], p["b"], p["m"]
        r = pow(a, b, m)
        stmt = f"Calcula {a}^{b} mod {m} (resto exacto)."
        return Problem("teoria_numeros", stmt,
                       {"type": "nt", "sub": "modpow", "answer": str(r)},
                       difficulty=0.3, canonical=f"nt-modpow|{a}|{b}|{m}")
    if kind == "crt":
        congr = list(zip(p["rems"], p["mods"]))
        res = N.crt(congr)
        x, M = res
        stmt = ("Resuelve el sistema por CRT: " +
                ", ".join(f"x ≡ {r} (mod {m})" for r, m in congr) + f".  Da x en [0, {M}).")
        return Problem("teoria_numeros", stmt,
                       {"type": "nt", "sub": "crt", "answer": str(x), "modulus": M},
                       difficulty=0.45, canonical=f"nt-crt|{p['rems']}|{p['mods']}")
    if kind == "diophantine":
        a, b, c = p["a"], p["b"], p["c"]
        sol = A.linear_diophantine(a, b, c)
        if sol is None:
            return None
        x0, y0, dx, dy = sol
        stmt = (f"Encuentra una solución entera de {a}x + {b}y = {c} "
                f"(da x₀ e y₀ con la fórmula familiar; cualquier solución válida se acepta "
                f"si sustituye exacto).")
        return Problem("teoria_numeros", stmt,
                       {"type": "nt", "sub": "diophantine",
                        "answer": f"x={x0}, y={y0}", "check": [a, b, c]},
                       difficulty=0.4, canonical=f"nt-dioph|{a}|{b}|{c}")
    if kind == "gcdlcm":
        a, b = p["a"], p["b"]
        stmt = f"Calcula mcd({a}, {b}) y mcm({a}, {b})."
        return Problem("teoria_numeros", stmt,
                       {"type": "nt", "sub": "gcdlcm",
                        "answer": f"mcd={math.gcd(a, b)}, mcm={a * b // math.gcd(a, b)}"},
                       difficulty=0.25, canonical=f"nt-gcd|{a}|{b}")
    if kind == "phi":
        n = p["n"]
        stmt = f"Calcula la función φ (totiente de Euler) de {n}."
        return Problem("teoria_numeros", stmt,
                       {"type": "nt", "sub": "phi", "answer": str(N.euler_phi(n))},
                       difficulty=0.4 + 0.1 * (n.bit_length() / 30),
                       canonical=f"nt-phi|{n}")
    n = p["n"]
    stmt = f"¿Es {n} un número feliz? (suma de cuadrados de dígitos iterada; responde sí/no)"
    return Problem("teoria_numeros", stmt,
                   {"type": "nt", "sub": "happy", "answer": "sí" if N.is_happy(n) else "no"},
                   difficulty=0.25, canonical=f"nt-happy|{n}")


# ====================================================================== #
#  10. Combinatoria
# ====================================================================== #

def _comb_sample(rng, d):
    kind = rng.choice(["perm", "comb", "repet", "circular", "anagrama",
                       "cambio", "caminos", "sobreyeyeco", "restriccion"])
    if kind == "perm":
        n = rng.randint(5, 9 + int(8 * d))
        r = rng.randint(2, min(n, 6))
        return {"kind": kind, "n": n, "r": r}
    if kind == "comb":
        n = rng.randint(6, 12 + int(20 * d))
        r = rng.randint(2, min(n, 7))
        return {"kind": kind, "n": n, "r": r}
    if kind == "repet":
        n = rng.randint(3, 7)
        k = rng.randint(2, 5)
        return {"kind": kind, "n": n, "k": k}
    if kind == "circular":
        n = rng.randint(4, 9 + int(6 * d))
        return {"kind": kind, "n": n}
    if kind == "anagrama":
        words = ["PERIODO", "MATEMATICA", "ALGORITMO", "PROBABILIDAD", "NUMEROS",
                 "INTEGRA", "SERIE", "FIBONACCI", "PRIMO", "DIGITO"]
        w = rng.choice(words)
        return {"kind": kind, "word": w}
    if kind == "cambio":
        coins = [1, 2, 5, 10]
        amount = rng.randint(10, 50 + int(150 * d))
        return {"kind": kind, "coins": coins, "amount": amount}
    if kind == "caminos":
        m = rng.randint(2, 6 + int(6 * d))
        n = rng.randint(2, 6 + int(6 * d))
        return {"kind": kind, "m": m, "n": n}
    if kind == "sobreyeyeco":
        n = rng.randint(3, 8 + int(4 * d))
        return {"kind": kind, "n": n}
    # restricción: números de k dígitos con condiciones
    k = rng.randint(3, 4)
    cond = rng.choice(["par", "mayor", "sin_repetidos", "divisible"])
    return {"kind": kind, "k": k, "cond": cond}


def _comb_build(p):
    kind = p["kind"]
    if kind == "perm":
        n, r = p["n"], p["r"]
        val = N.permutations_with_repetition  # no: permutaciones sin repetición
        val = math.perm(n, r)
        stmt = f"¿De cuántas formas se pueden ordenar {r} objetos de {n} distintos (sin repetición)?"
        return Problem("combinatoria", stmt,
                       {"type": "comb", "answer": str(val)},
                       difficulty=0.3 + 0.05 * r, canonical=f"comb-perm|{n}|{r}")
    if kind == "comb":
        n, r = p["n"], p["r"]
        stmt = f"¿De cuántas maneras se eligen {r} personas de un grupo de {n} (sin orden)?"
        return Problem("combinatoria", stmt,
                       {"type": "comb", "answer": str(math.comb(n, r))},
                       difficulty=0.3, canonical=f"comb-comb|{n}|{r}")
    if kind == "repet":
        n, k = p["n"], p["k"]
        stmt = f"Con {n} símbolos distintos, ¿cuántas palabras de longitud {k} se pueden formar (sí se permite repetir)?"
        return Problem("combinatoria", stmt,
                       {"type": "comb", "answer": str(n**k)},
                       difficulty=0.25, canonical=f"comb-rep|{n}|{k}")
    if kind == "circular":
        n = p["n"]
        stmt = f"¿De cuántas formas pueden sentarse {n} personas alrededor de una mesa circular (rotaciones equivalentes)?"
        return Problem("combinatoria", stmt,
                       {"type": "comb", "answer": str(math.factorial(n - 1))},
                       difficulty=0.35, canonical=f"comb-circ|{n}")
    if kind == "anagrama":
        w = p["word"]
        counts = {}
        for ch in w:
            counts[ch] = counts.get(ch, 0) + 1
        val = N.multinomial(*counts.values())
        stmt = f"¿Cuántos anagramas distintos tiene la palabra {w}?"
        return Problem("combinatoria", stmt,
                       {"type": "comb", "answer": str(val)},
                       difficulty=0.4, canonical=f"comb-anag|{w}")
    if kind == "cambio":
        coins, amount = p["coins"], p["amount"]
        dp = [0] * (amount + 1)
        dp[0] = 1
        for c in coins:
            for t in range(c, amount + 1):
                dp[t] += dp[t - c]
        stmt = f"¿De cuántas formas se puede pagar exactamente {amount} con monedas de {coins} (sin orden)?"
        return Problem("combinatoria", stmt,
                       {"type": "comb", "answer": str(dp[amount])},
                       difficulty=0.45, canonical=f"comb-cambio|{amount}|{tuple(coins)}")
    if kind == "caminos":
        m, n = p["m"], p["n"]
        stmt = f"En una cuadrícula, ¿cuántos caminos mínimos hay de (0,0) a ({m},{n}) usando solo pasos derecha/arriba?"
        return Problem("combinatoria", stmt,
                       {"type": "comb", "answer": str(math.comb(m + n, m))},
                       difficulty=0.35, canonical=f"comb-cam|{m}|{n}")
    if kind == "sobreyeyeco":
        n = p["n"]
        # desarreglos: D(n) = (n-1)(D(n-1)+D(n-2))
        D = [1, 0]
        for i in range(2, n + 1):
            D.append((i - 1) * (D[i - 1] + D[i - 2]))
        stmt = (f"¿Cuántas permutaciones de {n} elementos no dejan ningún elemento en su "
                f"posición original (desarreglos / problema del sombrero)?" )
        return Problem("combinatoria", stmt,
                       {"type": "comb", "answer": str(D[n])},
                       difficulty=0.5, canonical=f"comb-derr|{n}")
    # restricción por enumeración exacta
    k = p["k"]
    cond = p["cond"]
    lo, hi = 10 ** (k - 1), 10**k - 1
    valid = []
    target_mod = rng.choice([3, 4, 5, 6, 7, 9])
    mitad = hi // 2
    for x in range(lo, hi + 1):
        digits = [int(c) for c in str(x)]
        if cond == "par" and digits[-1] % 2 != 0:
            continue
        if cond == "mayor" and x <= mitad:
            continue
        if cond == "sin_repetidos" and len(set(digits)) != len(digits):
            continue
        if cond == "divisible" and x % target_mod != 0:
            continue
        valid.append(x)
    if not valid:
        return None
    labels = {
        "par": "son pares",
        "mayor": f"son mayores que {mitad}",
        "sin_repetidos": "tienen todos sus dígitos distintos",
        "divisible": f"son múltiplos de {target_mod}",
    }
    stmt = f"¿Cuántos números de {k} cifras {labels[cond]}?"
    return Problem("combinatoria", stmt,
                   {"type": "comb", "answer": str(len(valid))},
                   difficulty=0.4,
                   canonical=f"comb-restr|{k}|{cond}|{target_mod if cond=='divisible' else mitad}")


# ====================================================================== #
#  11. Probabilidad (ground truth exacto por enumeración/fracciones)
# ====================================================================== #

def _prob_sample(rng, d):
    kind = rng.choice(["dados", "cartas", "urna", "bayes", "monedas", "almenos"])
    if kind == "dados":
        ndice = 2 if d < 0.6 else rng.randint(2, 3)
        target = rng.randint(2, 6 * ndice)
        extra = rng.random() < 0.4
        return {"kind": kind, "ndice": ndice, "target": target, "extra": extra}
    if kind == "cartas":
        k = 2 if d < 0.7 else 3
        return {"kind": kind, "k": k}
    if kind == "urna":
        r = rng.randint(2, 8)
        b = rng.randint(2, 8)
        k = rng.randint(2, 3)
        return {"kind": kind, "r": r, "b": b, "k": k}
    if kind == "bayes":
        prev = Fraction(rng.randint(1, 20), 100)
        sens = Fraction(rng.randint(80, 99), 100)
        spec = Fraction(rng.randint(80, 99), 100)
        return {"kind": kind, "prev": prev, "sens": sens, "spec": spec}
    if kind == "monedas":
        n = rng.randint(3, 6 + int(4 * d))
        return {"kind": kind, "n": n}
    n = rng.randint(3, 8)
    return {"kind": kind, "n": n}


def _prob_build(p):
    kind = p["kind"]
    if kind == "dados":
        nd, target, extra = p["ndice"], p["target"], p["extra"]
        faces = range(1, 7)
        total = 0
        hits = 0
        for combo in itertools.product(faces, repeat=nd):
            total += 1
            s = sum(combo)
            if extra:
                # suma objetivo Y al menos dos dados con el mismo valor
                ok = (s == target and len(set(combo)) < nd)
            else:
                ok = (s == target)
            hits += ok
        g = math.gcd(hits, total)
        frac = Fraction(hits // g, total // g)
        cond_txt = (f"la suma sea {target} y al menos dos dados muestren el mismo valor"
                    if extra else f"la suma sea exactamente {target}")
        stmt = f"Se lanzan {nd} dados Justos. ¿Cuál es la probabilidad de que {cond_txt}? (fracción exacta)"
        return Problem("probabilidad", stmt,
                       {"type": "prob", "answer": _fmt(frac)},
                       difficulty=0.4 + 0.15 * (nd - 2) + (0.15 if extra else 0),
                       canonical=f"prob-dados|{nd}|{target}|{extra}")
    if kind == "cartas":
        k = p["k"]
        import itertools
        deck = list(range(52))
        total = math.comb(52, k)
        hits = 0
        # evento: las k cartas son del mismo palo
        for suit in range(4):
            hits += math.comb(13, k)
        frac = Fraction(hits, total)
        stmt = (f"De una baraja estándar de 52 cartas se extraen {k} cartas sin reemplazo. "
                f"¿Probabilidad exacta de que las {k} cartas sean del mismo palo?")
        return Problem("probabilidad", stmt,
                       {"type": "prob", "answer": _fmt(frac)},
                       difficulty=0.45, canonical=f"prob-cartas|{k}")
    if kind == "urna":
        r, b, k = p["r"], p["b"], p["k"]
        total = math.comb(r + b, k)
        hits = math.comb(r, k)
        frac = Fraction(hits, total)
        stmt = (f"Una urna tiene {r} bolas rojas y {b} azules. Se extraen {k} sin reemplazo. "
                f"¿Probabilidad exacta de que las {k} sean rojas?")
        return Problem("probabilidad", stmt,
                       {"type": "prob", "answer": _fmt(frac)},
                       difficulty=0.4, canonical=f"prob-urna|{r}|{b}|{k}")
    if kind == "bayes":
        prev, sens, spec = p["prev"], p["sens"], p["spec"]
        # P(enf) = prev·sens / (prev·sens + (1-prev)(1-spec))
        num = prev * sens
        den = num + (1 - prev) * (1 - spec)
        frac = Fraction(num.numerator * den.denominator, num.denominator * den.numerator) if den else Fraction(0)
        frac = num / den
        stmt = (f"Una prueba detecta una enfermedad con sensibilidad {float(sens)*100:.0f}% "
                f"(verdaderos positivos) y especificidad {float(spec)*100:.0f}% "
                f"(verdaderos negativos). La prevalencia es {float(prev)*100:.0f}%. "
                f"Si una persona da positivo, ¿cuál es la probabilidad exacta de estar enferma? (Teorema de Bayes)")
        return Problem("probabilidad", stmt,
                       {"type": "prob", "answer": _fmt(frac)},
                       difficulty=0.6, canonical=f"prob-bayes|{prev}|{sens}|{spec}")
    if kind == "monedas":
        n = p["n"]
        total = 2 ** n
        hits = total - 1  # al menos una cara... usar "exactamente k"? mejor: al menos una
        frac = Fraction(hits, total)
        stmt = f"Se lanzan {n} monedas justas. ¿Probabilidad exacta de obtener al menos una cara?"
        return Problem("probabilidad", stmt,
                       {"type": "prob", "answer": _fmt(frac)},
                       difficulty=0.35, canonical=f"prob-monedas|{n}")
    n = p["n"]
    # "al menos uno" con dados: prob de que al menos un 6 en n lanzamientos
    total = 6 ** n
    hits = total - 5 ** n
    frac = Fraction(hits, total)
    stmt = f"Se lanzan {n} dados. ¿Probabilidad exacta de obtener al menos un 6?"
    return Problem("probabilidad", stmt,
                   {"type": "prob", "answer": _fmt(frac)},
                   difficulty=0.4, canonical=f"prob-almenos|{n}")


# ====================================================================== #
#  12. Geometría
# ====================================================================== #

def _geo_sample(rng, d):
    kind = rng.choice(["ternas", "rectangulo", "circulo", "triangulo", "volumen"])
    if kind == "ternas":
        m = rng.randint(2, 5 + int(4 * d))
        n = rng.randint(1, m - 1)
        return {"kind": kind, "m": m, "n": n}
    if kind == "rectangulo":
        a = rng.randint(3, 20 + int(30 * d))
        b = rng.randint(3, 20 + int(30 * d))
        return {"kind": kind, "a": a, "b": b}
    if kind == "circulo":
        r = rng.randint(2, 15)
        ang = rng.choice([30, 45, 60, 90, 120, 135])
        return {"kind": kind, "r": r, "ang": ang}
    if kind == "triangulo":
        m = rng.randint(2, 6)
        n = rng.randint(1, m - 1) if m > 1 else 1
        k = rng.randint(1, 4)
        return {"kind": kind, "m": m, "n": n, "k": k}
    scale = rng.randint(2, 4 + int(4 * d))
    return {"kind": kind, "scale": scale}


def _geo_build(p):
    kind = p["kind"]
    if kind == "ternas":
        m, n = p["m"], p["n"]
        a, b, c = m*m - n*n, 2*m*n, m*m + n*n
        if a <= 0:
            a, b = b, a
        stmt = (f"Un triángulo rectángulo tiene catetos {a} y {b}. "
                f"¿Cuánto mide la hipotenusa?")
        return Problem("geometria", stmt,
                       {"type": "geo", "sub": "ternas", "inputs": [a, b],
                        "answer": str(c)},
                       difficulty=0.3, canonical=f"geo-terna|{a}|{b}")
    if kind == "rectangulo":
        a, b = p["a"], p["b"]
        area = a * b
        per = 2 * (a + b)
        stmt = (f"Un rectángulo tiene área {area} y perímetro {per}. "
                f"¿Cuáles son sus lados? (menor primero, formato: menor,mayor)")
        lo, hi = min(a, b), max(a, b)
        return Problem("geometria", stmt,
                       {"type": "geo", "sub": "rectangulo", "inputs": [area, per],
                        "answer": f"{lo},{hi}"},
                       difficulty=0.4, canonical=f"geo-rect|{area}|{per}")
    if kind == "circulo":
        r, ang = p["r"], p["ang"]
        # área del sector = π r² ang/360 → respuesta en múltiplos de π
        num = r * r * ang
        g = math.gcd(num, 360)
        n_, d_ = num // g, 360 // g
        if d_ == 1:
            ans = f"{n_}π"
        else:
            ans = f"{n_}π/{d_}"
        stmt = (f"Un círculo de radio {r}. ¿Área exacta del sector central de {ang}°? "
                f"(expresa como múltiplo de π, p.ej. '12π' o '5π/2')")
        return Problem("geometria", stmt,
                       {"type": "geo", "sub": "circulo", "inputs": [r, ang],
                        "answer": ans},
                       difficulty=0.35, canonical=f"geo-circ|{r}|{ang}")
    if kind == "triangulo":
        m, n, k = p["m"], p["n"], p["k"]
        # triángulo isósceles con lados enteros: base 2m, lados m²+n²... usar Heróniana:
        # lados: a = m²+n², b = m²+n², c = 2mn → isósceles; área por Herón exacta
        a = m*m + n*n
        b = a
        c = 2*m*n if n < m else 2*m*n
        if a + b <= c:  # degenerado
            return None
        s = (a + b + c) / 2
        # área² = s(s-a)(s-b)(s-c) — con a=b: área = c/4·sqrt(4a²-c²)... usar fracción
        area2_num = (a + b + c) * (b + c - a) * (a + c - b) * (a + b - c)
        # area = sqrt(area2)/4
        root = math.isqrt(area2_num)
        if root * root == area2_num:
            area = Fraction(root, 4)
            ans = _fmt(area)
            exact = True
        else:
            ans = f"{math.sqrt(area2_num)/4:.6f}"
            exact = False
        stmt = (f"Triángulo isósceles de lados {a}, {a} y {c}. "
                f"¿Cuánto vale su área? ({'valor exacto' if exact else 'decimal con 6 cifras'})")
        return Problem("geometria", stmt,
                       {"type": "geo", "sub": "triangulo", "inputs": [a, c],
                        "tolerance": None if exact else 1e-5,
                        "answer": ans},
                       difficulty=0.55, canonical=f"geo-tri|{a}|{c}")
    scale = p["scale"]
    v1, v2 = scale**3, (2 * scale) ** 3
    stmt = (f"Un cubo de arista {scale} tiene volumen {v1}. ¿Cuál es el volumen de un "
            f"cubo de arista {2 * scale}?")
    return Problem("geometria", stmt,
                   {"type": "geo", "sub": "volumen", "inputs": [scale],
                    "answer": str(v2)},
                   difficulty=0.25, canonical=f"geo-vol|{scale}")


# ====================================================================== #
#  13. Aritmética
# ====================================================================== #

def _arith_sample(rng, d):
    kind = rng.choice(["cadena", "interes", "porcentaje", "suma_potencias", "promedio"])
    if kind == "cadena":
        n1 = rng.randint(10, 99) if d < 0.5 else rng.randint(100, 999)
        n2 = rng.randint(10, 99)
        n3 = rng.randint(2, 9)
        op = rng.choice(["*", "+", "-"])
        return {"kind": kind, "n1": n1, "n2": n2, "n3": n3, "op": op}
    if kind == "interes":
        c = rng.randint(100, 5000) if d < 0.5 else rng.randint(1000, 50000)
        rate = Fraction(rng.randint(3, 15), 2)  # % con medio punto
        years = rng.randint(2, 5 + int(5 * d))
        return {"kind": kind, "c": c, "rate": rate, "years": years}
    if kind == "porcentaje":
        base = rng.randint(50, 900)
        pct = Fraction(rng.randint(5, 95), rng.choice([1, 2, 4]))
        return {"kind": kind, "base": base, "pct": pct}
    if kind == "suma_potencias":
        n = rng.randint(5, 15 + int(35 * d))
        k = rng.choice([1, 2, 3])
        return {"kind": kind, "n": n, "k": k}
    vals = [rng.randint(10, 200) for _ in range(rng.randint(4, 6))]
    return {"kind": kind, "vals": vals}


def _arith_build(p):
    kind = p["kind"]
    if kind == "cadena":
        n1, n2, n3, op = p["n1"], p["n2"], p["n3"], p["op"]
        if op == "*":
            expr_s = f"({n1} + {n2}) * {n3}"
            val = (n1 + n2) * n3
        elif op == "+":
            expr_s = f"{n1} * {n2} + {n3}"
            val = n1 * n2 + n3
        else:
            expr_s = f"{n1} * {n2} - {n3}"
            val = n1 * n2 - n3
        stmt = f"Calcula con exactitud: {expr_s}"
        return Problem("aritmetica", stmt,
                       {"type": "expr", "answer": str(val)},
                       difficulty=0.2, canonical=f"arith|{expr_s}")
    if kind == "interes":
        c, rate, years = p["c"], _fr(p["rate"]), p["years"]
        factor = 1 + rate / 100
        final = Fraction(c) * factor ** years
        stmt = (f"Capital de {c} € al {float(rate):g}% anual compuesto durante {years} años. "
                f"¿Monto final exacto? (fracción o decimal exacto)")
        return Problem("aritmetica", stmt,
                       {"type": "expr", "answer": _fmt(final)},
                       difficulty=0.45, canonical=f"arith-int|{c}|{rate}|{years}")
    if kind == "porcentaje":
        base, pct = p["base"], _fr(p["pct"])
        val = Fraction(base) * pct / 100
        stmt = f"Calcula el {float(pct):g}% de {base}."
        return Problem("aritmetica", stmt,
                       {"type": "expr", "answer": _fmt(val)},
                       difficulty=0.3, canonical=f"arith-pct|{base}|{pct}")
    if kind == "suma_potencias":
        n, k = p["n"], p["k"]
        if k == 1:
            val = n * (n + 1) // 2
            formula = "n(n+1)/2"
        elif k == 2:
            val = n * (n + 1) * (2 * n + 1) // 6
            formula = "n(n+1)(2n+1)/6"
        else:
            val = (n * (n + 1) // 2) ** 2
            formula = "(n(n+1)/2)²"
        stmt = f"Calcula la suma 1^{k} + 2^{k} + … + {n}^{k} (valor exacto)."
        return Problem("aritmetica", stmt,
                       {"type": "expr", "answer": str(val), "formula": formula},
                       difficulty=0.35 + 0.1 * k, canonical=f"arith-sum|{n}|{k}")
    vals = p["vals"]
    total = sum(vals)
    stmt = f"Calcula el promedio exacto de: {', '.join(map(str, vals))} (fracción si no es entero)."
    return Problem("aritmetica", stmt,
                   {"type": "expr", "answer": _fmt(Fraction(total, len(vals)))},
                   difficulty=0.25, canonical=f"arith-prom|{tuple(vals)}")


# ====================================================================== #
#  14. Lógica (puzles numéricos con respuesta única garantizada)
# ====================================================================== #

_LOGIC_SPACE = list(range(11, 100))  # números de 2 cifras


def _logic_sample(rng, d):
    for _attempt in range(200):
        constraints = []
        structured = []
        pool = [
            ("par", lambda x: x % 2 == 0),
            ("impar", lambda x: x % 2 == 1),
            ("mayor_que", ("gt", rng.randint(20, 80))),
            ("menor_que", ("lt", rng.randint(30, 95))),
            ("suma_digitios", ("ds", rng.randint(5, 15))),
            ("divisible", ("div", rng.choice([3, 4, 5, 6, 7, 8, 9, 11, 13]))),
            ("cuadrado_perfecto", lambda x: N.is_square(x)),
            ("digitos_diferencia", ("dd", rng.randint(1, 7))),
            ("primo", lambda x: N.is_probable_prime(x)),
            ("feliz", lambda x: N.is_happy(x)),
        ]
        rng.shuffle(pool)
        survivors = list(_LOGIC_SPACE)
        used = set()
        for item in pool:
            if len(survivors) == 1:
                break
            if rng.random() > (0.75 - 0.3 * d):
                continue
            name, pred = item
            if isinstance(pred, tuple):
                kind, val = pred
                if kind in used:
                    continue
                used.add(kind)
                if kind == "gt":
                    survivors = [x for x in survivors if x > val]
                    label = f"mayor que {val}"
                elif kind == "lt":
                    survivors = [x for x in survivors if x < val]
                    label = f"menor que {val}"
                elif kind == "ds":
                    survivors = [x for x in survivors if N.digit_sum(x) == val]
                    label = f"la suma de sus dígitos es {val}"
                elif kind == "div":
                    survivors = [x for x in survivors if x % val == 0]
                    label = f"divisible entre {val}"
                elif kind == "dd":
                    survivors = [x for x in survivors
                                 if abs(int(str(x)[0]) - int(str(x)[1])) == val]
                    label = f"la diferencia de sus dígitos es {val}"
                else:
                    continue
                structured.append([kind, val])
            else:
                if name in used:
                    continue
                used.add(name)
                survivors = [x for x in survivors if pred(x)]
                label = {"par": "es par", "impar": "es impar",
                         "cuadrado_perfecto": "es cuadrado perfecto",
                         "primo": "es primo", "feliz": "es feliz"}.get(name, name)
                structured.append([name, None])
            constraints.append(label)
        if len(survivors) == 1 and len(constraints) >= 2:
            return {"answer": survivors[0], "constraints": constraints,
                    "structured": structured}
    return {"answer": None, "constraints": [], "structured": []}


def _logic_build(p):
    if p["answer"] is None:
        return None
    ans = p["answer"]
    cons = "; ".join(p["constraints"])
    stmt = (f"Soy un número de dos cifras que {cons}. ¿Qué número soy?")
    return Problem("logica", stmt,
                   {"type": "logic", "answer": str(ans),
                    "constraints_struct": p.get("structured", [])},
                   difficulty=0.45,
                   canonical=f"logic|{ans}|{tuple(sorted(p['constraints']))}")


# ====================================================================== #
#  15. Avanzado (modulares, series, identidades)
# ====================================================================== #

def _adv_sample(rng, d):
    kind = rng.choice(["congruencia", "geometrica_renal", "fib_identidad",
                       "telescoping", "perfecta"])
    if kind == "congruencia":
        m = rng.choice([13, 17, 19, 23, 29, 31])
        a = rng.randint(2, m - 2)
        x0 = rng.randint(0, m - 1)
        b = (a * x0) % m
        return {"kind": kind, "a": a, "b": b, "m": m, "x0": x0}
    if kind == "geometrica_renal":
        r = Fraction(rng.randint(1, 5), rng.choice([2, 3, 4]))
        n = rng.randint(3, 6 + int(6 * d))
        a1 = rng.randint(2, 9)
        return {"kind": kind, "a1": a1, "r": r, "n": n}
    if kind == "fib_identidad":
        m = rng.randint(4, 12)
        n = rng.randint(2, 6)
        return {"kind": kind, "m": m, "n": n}
    if kind == "telescoping":
        k = rng.randint(2, 6)
        n = rng.randint(5, 12 + int(20 * d))
        return {"kind": kind, "k": k, "n": n}
    # perfecta: ¿es potencia perfecta?
    b = rng.randint(2, 9)
    e = rng.randint(2, 4)
    n = b**e
    if rng.random() < 0.5:
        n += rng.choice([-1, 1, 2])
    return {"kind": kind, "n": n}


def _adv_build(p):
    kind = p["kind"]
    if kind == "congruencia":
        a, b, m = p["a"], p["b"], p["m"]
        g = math.gcd(a, m)
        x0 = p["x0"]
        stmt = f"Resuelve la congruencia lineal: {a}x ≡ {b} (mod {m}). Da la menor x ≥ 0."
        ans = x0 % m
        return Problem("avanzado", stmt,
                       {"type": "nt", "sub": "congruencia", "answer": str(ans)},
                       difficulty=0.5, canonical=f"adv-cong|{a}|{b}|{m}")
    if kind == "geometrica_renal":
        a1, r, n = p["a1"], _fr(p["r"]), p["n"]
        total = a1 * (1 - r**n) / (1 - r) if r != 1 else a1 * n
        stmt = (f"Suma exacta de la progresión geométrica: {a1} + ({_fmt(r)})·{a1} + … "
                f"con {n} términos (primero {a1}, razón {_fmt(r)}).")
        return Problem("avanzado", stmt,
                       {"type": "expr", "sub": "geometrica",
                        "inputs": [a1, _fmt(r), n],
                        "answer": _fmt(total)},
                       difficulty=0.5, canonical=f"adv-geo|{a1}|{r}|{n}")
    if kind == "fib_identidad":
        m, n = p["m"], p["n"]
        # identidad: F(m+n) = F(m)F(n+1) + F(m-1)F(n)
        fm, fm1 = N.fib(m), N.fib(m + 1)
        fn, fn1 = N.fib(n), N.fib(n + 1)
        val = fm * fn1 + N.fib(m - 1) * fn
        assert val == N.fib(m + n)
        stmt = (f"Usando la identidad de Fibonacci F(m+n) = F(m)·F(n+1) + F(m−1)·F(n), "
                f"calcula F({m+n}) dados F({m})={fm}, F({m-1})={N.fib(m-1)}, F({n})={fn}, "
                f"F({n+1})={fn1}.")
        return Problem("avanzado", stmt,
                       {"type": "expr", "sub": "fib", "inputs": [m, n],
                        "answer": str(val)},
                       difficulty=0.5, canonical=f"adv-fib|{m}|{n}")
    if kind == "telescoping":
        k, n = p["k"], p["n"]
        # suma 1/(i(i+k)) = (1/k)(1/hyp(1) - 1/(n+k))... suma i=1..n de 1/(i(i+k))
        total = Fraction(0)
        for i in range(1, n + 1):
            total += Fraction(1, i * (i + k))
        stmt = (f"Calcula la suma exacta (fracción irreducible): "
                f"Σ(i=1..{n}) 1/(i·(i+{k}))")
        return Problem("avanzado", stmt,
                       {"type": "expr", "answer": _fmt(total)},
                       difficulty=0.55, canonical=f"adv-tel|{k}|{n}")
    n = p["n"]
    pp = N.perfect_power(n)
    is_pp = pp is not None
    stmt = f"¿Es {n} una potencia perfecta (b^e con e≥2)? Responde 'sí: b^e' o 'no'."
    ans = f"sí: {pp[0]}^{pp[1]}" if is_pp else "no"
    return Problem("avanzado", stmt,
                   {"type": "nt", "sub": "perfecta", "answer": ans},
                   difficulty=0.4, canonical=f"adv-pp|{n}")


# ====================================================================== #
#  Registro y API del explorador
# ====================================================================== #

GENERATORS = {
    "algebra_linear": (_linear_sample, _linear_build),
    "word_linear": (_word_linear_sample, _word_linear_build),
    "algebra_cuadratica": (_cuadratica_sample, _cuadratica_build),
    "algebra_cubica": (_cubica_sample, _cubica_build),
    "algebra_cuartica": (_cuartica_sample, _cuartica_build),
    "sistemas": (_system_sample, _system_build),
    "secuencias": (_seq_poly_sample, _seq_poly_build),
    "recurrencias": (_seq_rec_sample, _seq_rec_build),
    "series_conocidas": (_seq_known_sample, _seq_known_build),
    "teoria_numeros": (_nt_sample, _nt_build),
    "combinatoria": (_comb_sample, _comb_build),
    "probabilidad": (_prob_sample, _prob_build),
    "geometria": (_geo_sample, _geo_build),
    "aritmetica": (_arith_sample, _arith_build),
    "logica": (_logic_sample, _logic_build),
    "avanzado": (_adv_sample, _adv_build),
}


class Explorer:
    """Genera problemas nuevos (nunca vistos), los muta (evolución) y los
    compone, siempre con ground truth exacto y deduplicación por fingerprint."""

    def __init__(self, knowledge=None, seed: int | None = None):
        self.knowledge = knowledge
        self.rng = random.Random(seed)

    # ------------------------------------------------------------------ #
    def _try_generate(self, domain: str | None, difficulty: float) -> Problem | None:
        if domain:
            if domain in GENERATORS:
                families = [domain]
            else:
                families = [f for f in GENERATORS if f.startswith(domain)]
                if not families:
                    raise ValueError(
                        f"Dominios desconocidos: {domain}. Opciones: {', '.join(GENERATORS)}")
        else:
            families = list(GENERATORS)
        family = self.rng.choice(families)
        sample, build = GENERATORS[family]
        try:
            params = sample(self.rng, difficulty)
        except Exception:  # noqa: BLE001
            return None
        if params is None:
            return None
        try:
            prob = build(params)
        except Exception:  # noqa: BLE001
            return None
        if prob is None:
            return None
        return prob

    def generate(self, domain: str | None = None, difficulty: float = 0.5,
                 attempts: int = 60) -> Problem | None:
        """Problema nuevo garantizado (fingerprint no visto)."""
        for _ in range(attempts):
            prob = self._try_generate(domain, difficulty)
            if prob is None:
                continue
            if self.knowledge is None or not self.knowledge.problem_exists(prob.fingerprint):
                return prob
        return None

    def generate_batch(self, n: int, domain: str | None = None,
                       dmin: float = 0.3, dmax: float = 1.0) -> list[Problem]:
        out = []
        seen = set()
        guard = 0
        while len(out) < n and guard < n * 40:
            guard += 1
            diff = self.rng.uniform(dmin, dmax)
            prob = self.generate(domain, diff)
            if prob is None:
                continue
            if prob.fingerprint in seen:
                continue
            seen.add(prob.fingerprint)
            out.append(prob)
        return out

    # ------------------------------------------------------------------ #
    def evolve(self, problem: Problem, bump: float = 0.08) -> Problem | None:
        """Variante mutada de un problema ya resuelto: parámetros movidos,
        ground truth recomputado → problema nuevo (fingerprint distinto)."""
        pl = problem.payload
        ptype = pl.get("type")
        mutated: Problem | None = None
        try:
            if ptype == "equation" and problem.domain in (
                    "algebra_cuadratica", "algebra_cubica", "algebra_cuartica"):
                degree = {"algebra_cuadratica": 2, "algebra_cubica": 3,
                          "algebra_cuartica": 4}[problem.domain]
                new_params = {
                    "degree": degree,
                    "scale": self.rng.choice([1, 2]),
                    "kind": "rational",
                    "roots": [
                        [_fmt(Fraction(self.rng.randint(-8, 8), self.rng.choice([1, 1, 2]))),
                         None, None]
                        for _ in range(degree)
                    ],
                }
                mutated = _build_poly_problem(new_params, problem.domain,
                                              "Resuelve la ecuación (variante evolucionada)")
            elif ptype == "sequence":
                terms = pl["terms"]
                delta = self.rng.randint(1, 5)
                new_terms = [t + delta * i for i, t in enumerate(terms)]
                if self.rng.random() < 0.5:
                    new_terms = [t * 2 for t in new_terms]
                # ground truth solo si el analizador verifica la variante completa
                hyps = P.analyze_sequence(new_terms, k_next=2)
                if not (hyps and hyps[0].next_terms):
                    mutated = None
                else:
                    new_ans = str(hyps[0].next_terms[0])
                    mutated = Problem(
                        problem.domain,
                        f"Variante evolucionada — continúa: {', '.join(map(str, new_terms))}, …",
                        {"type": "sequence", "terms": new_terms, "answer": new_ans,
                         "kind": pl.get("kind", "polynomial"),
                         "evolved_from": problem.fingerprint},
                        difficulty=min(1.0, problem.difficulty + bump),
                        source="evolved",
                        canonical=f"evoseq|{problem.domain}|{','.join(map(str, new_terms))}")
            elif ptype == "nt" and pl.get("sub") == "factor":
                n = int(pl.get("n", 0)) or 0
                # factor del enunciado original no siempre está en payload: usar answer
                pass
        except Exception:  # noqa: BLE001
            mutated = None
        if mutated is None:
            # fallback genérico: regenerar familia con dificultad mayor
            mutated = self._try_generate(problem.domain,
                                         min(1.0, problem.difficulty + bump))
            if mutated is not None:
                mutated.source = "evolved"
        if mutated is None:
            return None
        return mutated

    # ------------------------------------------------------------------ #
    def compose(self, p1: Problem, p2: Problem) -> Problem:
        """Compone dos problemas resueltos en uno multi-parte (nuevo)."""
        stmt = (f"[Problema compuesto — dos partes]\nPARTE A: {p1.statement}\n\n"
                f"PARTE B: {p2.statement}")
        return Problem(
            "compuesto", stmt,
            {"type": "composed",
             "answers": {"A": p1.payload.get("answer"), "B": p2.payload.get("answer")},
             "parts": [p1.fingerprint, p2.fingerprint],
             "difficulty": max(p1.difficulty, p2.difficulty)},
            difficulty=min(1.0, max(p1.difficulty, p2.difficulty) + 0.05),
            source="composed",
            canonical=f"comp|{p1.fingerprint}|{p2.fingerprint}")
