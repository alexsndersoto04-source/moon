"""Motor de patrones del MOTOR: análisis de secuencias y estructuras.

Detecta y VERIFICA hipótesis (nunca adivina sin comprobar):
  - aritmética, geométrica, periódica
  - polinómica (diferencias finitas + forma cerrada de Lagrange/Newton)
  - recurrencia lineal (Berlekamp-Massey exacto sobre Q + orden mínimo)
  - secuencias conocidas (base de datos interna con IDs estilo OEIS)
  - intercaladas (pares índice par/impar), alternantes de signo,
    concatenación de enteros
Cada hipótesis se ajusta con los primeros términos y se valida contra
los restantes: solo se devuelve si predice TODOS los términos dados.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from fractions import Fraction

from . import expr as X

# ---------------------------------------------------------------------- #
#  Base de datos de secuencias conocidas (valores + fórmula + OEIS)
# ---------------------------------------------------------------------- #

def _gen(n, fn):
    return [fn(i) for i in range(n)]


def _fib(n):
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def _lucas(n):
    a, b = 2, 1
    for _ in range(n):
        a, b = b, a + b
    return a


KNOWN_SEQUENCES = [
    {"id": "A000045", "name": "Fibonacci", "formula": "F(n)=F(n-1)+F(n-2), F(0)=0, F(1)=1",
     "terms": _gen(20, lambda i: _fib(i))},
    {"id": "A000032", "name": "Lucas", "formula": "L(n)=L(n-1)+L(n-2), L(0)=2, L(1)=1",
     "terms": _gen(20, lambda i: _lucas(i))},
    {"id": "A000129", "name": "Pell", "formula": "P(n)=2P(n-1)+P(n-2)",
     "terms": [0, 1, 2, 5, 12, 29, 70, 169, 408, 985, 2378, 5741]},
    {"id": "A001045", "name": "Jacobsthal", "formula": "J(n)=J(n-1)+2J(n-2)",
     "terms": [0, 1, 1, 3, 5, 11, 21, 43, 85, 171, 341, 683]},
    {"id": "A000079", "name": "Potencias de 2", "formula": "a(n)=2^n",
     "terms": _gen(20, lambda i: 2**i)},
    {"id": "A000244", "name": "Potencias de 3", "formula": "a(n)=3^n",
     "terms": _gen(14, lambda i: 3**i)},
    {"id": "A000351", "name": "Potencias de 4", "formula": "a(n)=4^n",
     "terms": _gen(12, lambda i: 4**i)},
    {"id": "A000225", "name": "Números de Mersenne", "formula": "a(n)=2^n - 1",
     "terms": _gen(16, lambda i: 2**i - 1)},
    {"id": "A057732", "name": "2^n + 1", "formula": "a(n)=2^n + 1",
     "terms": _gen(14, lambda i: 2**i + 1)},
    {"id": "A000027", "name": "Naturales (desde 1)", "formula": "a(n)=n",
     "terms": _gen(24, lambda i: i + 1)},
    {"id": "A001477", "name": "Naturales (desde 0)", "formula": "a(n)=n",
     "terms": _gen(24, lambda i: i)},
    {"id": "A005843", "name": "Pares", "formula": "a(n)=2n",
     "terms": _gen(20, lambda i: 2 * i)},
    {"id": "A005408", "name": "Impares", "formula": "a(n)=2n+1",
     "terms": _gen(20, lambda i: 2 * i + 1)},
    {"id": "A000290", "name": "Cuadrados", "formula": "a(n)=n²",
     "terms": _gen(24, lambda i: i * i)},
    {"id": "A000578", "name": "Cubos", "formula": "a(n)=n³",
     "terms": _gen(16, lambda i: i**3)},
    {"id": "A000217", "name": "Triangulares", "formula": "a(n)=n(n+1)/2",
     "terms": _gen(20, lambda i: i * (i + 1) // 2)},
    {"id": "A000326", "name": "Pentagonales", "formula": "a(n)=n(3n-1)/2",
     "terms": _gen(18, lambda i: i * (3 * i - 1) // 2)},
    {"id": "A000384", "name": "Hexagonales", "formula": "a(n)=n(2n-1)",
     "terms": _gen(18, lambda i: i * (2 * i - 1))},
    {"id": "A000096", "name": "Cuadrados menos 1", "formula": "a(n)=n²-1",
     "terms": _gen(20, lambda i: i * i - 1)},
    {"id": "A002522", "name": "Cuadrados más 1", "formula": "a(n)=n²+1",
     "terms": _gen(20, lambda i: i * i + 1)},
    {"id": "A000142", "name": "Factoriales", "formula": "a(n)=n!",
     "terms": _gen(14, lambda i: math.factorial(i))},
    {"id": "A000108", "name": "Catalan", "formula": "C(n)=(2n)!/(n!(n+1)!)",
     "terms": _gen(14, lambda i: math.comb(2 * i, i) // (i + 1))},
    {"id": "A000110", "name": "Bell (particiones)", "formula": "S(n) números de Bell",
     "terms": [1, 1, 2, 5, 15, 52, 203, 877, 4140, 21147, 115975, 678570]},
    {"id": "A000040", "name": "Primos", "formula": "a(n)=n-ésimo primo",
     "terms": [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71,
               73, 79, 83, 89, 97, 101, 103, 107, 109, 113]},
    {"id": "A002808", "name": "Compuestos", "formula": "a(n)=n-ésimo compuesto",
     "terms": [4, 6, 8, 9, 10, 12, 14, 15, 16, 18, 20, 21, 22, 24, 25, 26, 27, 28,
               30, 32, 33, 34, 35, 36]},
    {"id": "A002275", "name": "Repunits", "formula": "a(n)=(10^n - 1)/9",
     "terms": _gen(11, lambda i: (10**i - 1) // 9 if i else 0)},
    {"id": "A002283", "name": "10^n - 1", "formula": "a(n)=10^n - 1",
     "terms": _gen(10, lambda i: 10**i - 1)},
    {"id": "A000330", "name": "Piramidales cuadrados", "formula": "a(n)=n(n+1)(2n+1)/6",
     "terms": _gen(16, lambda i: i * (i + 1) * (2 * i + 1) // 6)},
    {"id": "A000292", "name": "Tetraedrales (piramidales cúbicos)", "formula": "a(n)=n(n+1)(n+2)/6",
     "terms": _gen(14, lambda i: i * (i + 1) * (i + 2) // 6)},
    {"id": "A001248", "name": "Cuadrados de primos", "formula": "a(n)=p(n)²",
     "terms": [4, 9, 25, 49, 121, 169, 289, 361, 529, 841, 961, 1369, 1681, 1849]},
    {"id": "A007770", "name": "Números felices", "formula": None,
     "terms": [1, 7, 10, 13, 19, 23, 28, 31, 32, 44, 49, 68, 70, 79, 82, 86, 91, 94, 97, 100]},
    {"id": "A001519", "name": "Fibonacci en posiciones pares (1,3,8,21…)", "formula": None,
     "terms": [1, 3, 8, 21, 55, 144, 377, 987, 2584, 6765, 17711, 46368]},
    {"id": "A000045s", "name": "Fibonacci desplazada (1,1,2,3…)", "formula": None,
     "terms": [1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144]},
    {"id": "A000312", "name": "n^n (autopotencias)", "formula": "a(n)=n^n",
     "terms": _gen(10, lambda i: i**i)},
]


# ---------------------------------------------------------------------- #
#  Hipótesis
# ---------------------------------------------------------------------- #

@dataclass
class Hypothesis:
    kind: str                      # "arithmetic" | "geometric" | ...
    formula: str                   # descripción legible
    next_terms: list = field(default_factory=list)
    params: dict = field(default_factory=dict)
    verified: bool = False         # predice TODOS los términos dados
    matched: int = 0               # términos explicados
    confidence: float = 0.5        # se recalibra con el historial (knowledge)

    def display_next(self) -> str:
        vals = []
        for t in self.next_terms[:5]:
            vals.append(str(t.numerator) if isinstance(t, Fraction) and t.denominator == 1 else str(t))
        return ", ".join(vals)


# ---------------------------------------------------------------------- #
#  Berlekamp-Massey exacto sobre Q
# ---------------------------------------------------------------------- #

def berlekamp_massey(seq: list[Fraction]) -> tuple[int, list[Fraction]]:
    """Devuelve (orden L, coef c) con s[n] = Σ c[i]·s[n-1-i]."""
    n = len(seq)
    C = [Fraction(1)] + [Fraction(0)] * n
    B = [Fraction(1)] + [Fraction(0)] * n
    L, m, b_prev = 0, -1, Fraction(1)
    for N in range(n):
        d = seq[N] + sum(C[i] * seq[N - i] for i in range(1, L + 1))
        if d == 0:
            m += 1
            continue
        factor = d / b_prev
        T = list(C)
        shift = N - m
        if shift >= 0:
            for i in range(len(B)):
                if shift + i < len(C):
                    C[shift + i] -= factor * B[i]
        if 2 * L <= N:
            L = N + 1 - L
            B = T
            b_prev = d
            m = 0
        else:
            m += 1
    return L, [-C[i] for i in range(1, L + 1)]


def _recurrence_extend(init: list[Fraction], coef: list[Fraction], count: int) -> list[Fraction]:
    seq = list(init)
    L = len(coef)
    while len(seq) < len(init) + count:
        nxt = sum(coef[i] * seq[len(seq) - 1 - i] for i in range(L))
        seq.append(nxt)
    return seq


def _fit_recurrence_order(terms: list[Fraction], order: int):
    """Ajuste por eliminación gaussiana: s[n]=Σ c_i s[n-1-i], n=order..len-1."""
    n = len(terms)
    if n <= order:
        return None
    rows = []
    rhs = []
    for k in range(order, n):
        rows.append([terms[k - 1 - i] for i in range(order)])
        rhs.append(terms[k])
    # gauss-jordan
    m = order
    A = [row[:] + [rhs[i]] for i, row in enumerate(rows)]
    piv_row = 0
    where = [-1] * m
    for col in range(m):
        piv = None
        for r in range(piv_row, len(A)):
            if A[r][col] != 0:
                piv = r
                break
        if piv is None:
            continue
        A[piv_row], A[piv] = A[piv], A[piv_row]
        pr = A[piv_row][col]
        A[piv_row] = [v / pr for v in A[piv_row]]
        for r in range(len(A)):
            if r != piv_row and A[r][col] != 0:
                f = A[r][col]
                A[r] = [a - f * b for a, b in zip(A[r], A[piv_row])]
        where[col] = piv_row
        piv_row += 1
    if any(where[c] == -1 for c in range(m)):
        return None  # sistema subdeterminado: no es univoco
    coef = [A[where[c]][m] for c in range(m)]
    return coef


# ---------------------------------------------------------------------- #
#  Diferencias finitas / polinomios
# ---------------------------------------------------------------------- #

def finite_differences(terms):
    levels = [list(terms)]
    while True:
        prev = levels[-1]
        if len(prev) < 2:
            break
        nxt = [prev[i + 1] - prev[i] for i in range(len(prev) - 1)]
        levels.append(nxt)
        if all(c == 0 for c in nxt):
            break
        if len(levels) > 12:
            break
    return levels


def _poly_from_values(xs: list[int], ys: list[Fraction], var: str = "n"):
    """Interpolación de Lagrange → coeficientes (orden índice=grado)."""
    poly = [Fraction(0)]
    for i, (xi, yi) in enumerate(zip(xs, ys)):
        if yi == 0:
            continue
        # base de Lagrange
        num = [Fraction(1)]
        den = Fraction(1)
        for j, xj in enumerate(xs):
            if i == j:
                continue
            num = X.poly_mul(num, [Fraction(-xj), Fraction(1)])
            den *= (xi - xj)
        poly = X.poly_add(poly, X.poly_scale(num, yi / den))
    return X.poly_trim(poly)


# ---------------------------------------------------------------------- #
#  Análisis principal
# ---------------------------------------------------------------------- #

def _to_fraction_list(terms) -> list[Fraction]:
    out = []
    for t in terms:
        if isinstance(t, Fraction):
            out.append(t)
        elif isinstance(t, int):
            out.append(Fraction(t))
        elif isinstance(t, float):
            f = Fraction(t).limit_denominator(10**9)
            out.append(f)
        else:
            raise ValueError(f"término no numérico: {t!r}")
    return out


def parse_sequence_text(text: str) -> list[Fraction]:
    """Extrae términos de texto separado por comas/espacios/puntos y coma."""
    import re
    text = text.strip()
    # quitar prefijos tipo "a_n =", "secuencia:"
    text = re.sub(r"^[^0-9\-+(]*", "", text)
    parts = re.split(r"[,;\s]+", text)
    terms = []
    for p in parts:
        p = p.strip().rstrip(".")
        if not p:
            continue
        if re.fullmatch(r"[+-]?\d+(\.\d+)?", p) or re.fullmatch(r"[+-]?\d+/\d+", p):
            terms.append(Fraction(p))
    return terms


def _check_arithmetic(terms, k_next=5) -> Hypothesis | None:
    if len(terms) < 3:
        return None
    d = terms[1] - terms[0]
    if all(terms[i + 1] - terms[i] == d for i in range(len(terms) - 1)):
        nxt = [terms[-1] + d * i for i in range(1, k_next + 1)]
        return Hypothesis("arithmetic",
                          f"a(n) = {terms[0]} + (n-1)·({d})",
                          nxt, {"d": d}, verified=True, matched=len(terms))
    return None


def _check_geometric(terms, k_next=5) -> Hypothesis | None:
    if len(terms) < 3:
        return None
    if terms[0] == 0 or any(t == 0 for t in terms):
        return None
    r = terms[1] / terms[0]
    if all(terms[i + 1] == terms[i] * r for i in range(len(terms) - 1)):
        nxt = [terms[-1] * r**i for i in range(1, k_next + 1)]
        return Hypothesis("geometric",
                          f"a(n) = {terms[0]}·({r})^(n-1)",
                          nxt, {"r": r}, verified=True, matched=len(terms))
    return None


def _check_periodic(terms) -> Hypothesis | None:
    n = len(terms)
    for p in range(1, max(2, n // 2) + 1):
        if all(terms[i] == terms[i % p] for i in range(n)):
            nxt = [terms[i % p] for i in range(n, n + 5)]
            return Hypothesis("periodic", f"periódica de período {p}",
                              nxt, {"period": p}, verified=True, matched=n)
    return None


def _check_polynomial(terms, k_next=5) -> Hypothesis | None:
    n = len(terms)
    if n < 3:
        return None
    levels = finite_differences(terms)
    for d, level in enumerate(levels[1:], start=1):
        if len(level) >= 1 and all(c == level[0] for c in level):
            # diferencias d-ésimas constantes → grado d (o d-1)
            deg = d
            xs = list(range(1, n + 1))
            if n < deg + 3:
                # menos de 2 puntos de holdout: riesgo alto de sobreajuste
                return None
            poly = _poly_from_values(xs[: deg + 1], terms[: deg + 1])
            if poly_degree_check(poly, terms, xs):
                nxt = [X.poly_eval(poly, x) for x in range(n + 1, n + k_next + 1)]
                formula = f"a(n) = {X.poly_to_str(poly)}"
                return Hypothesis("polynomial", formula, nxt,
                                  {"degree": deg, "coeffs": [str(c) for c in poly]},
                                  verified=True, matched=n)
    return None


def poly_degree_check(poly, terms, xs):
    return all(X.poly_eval(poly, x) == y for x, y in zip(xs, terms))


def _check_recurrence(terms, k_next=5) -> Hypothesis | None:
    """Recurrencia lineal de orden mínimo con verificación real (holdout)."""
    n = len(terms)
    if n < 5:
        return None
    for order in range(1, min(5, (n - 1) // 2) + 1):
        if n - order <= order:
            continue  # sin holdout: el ajuste sería trivial
        coef = _fit_recurrence_order(terms, order)
        if coef is None:
            continue
        pred = _recurrence_extend(terms[:order], coef, n - order + k_next)
        if pred[:n] == terms:
            formula = "a(n) = " + " + ".join(
                (f"({c})·a(n−{i+1})" if c not in (1, -1) else
                 ("a(n−%d)" % (i + 1)) if c == 1 else ("−a(n−%d)" % (i + 1)))
                for i, c in enumerate(coef) if c != 0)
            return Hypothesis("recurrence", formula, pred[n:],
                              {"order": order, "coef": [str(c) for c in coef]},
                              verified=True, matched=n)
    # Berlekamp-Massey como último recurso
    L, coef = berlekamp_massey(terms)
    if 1 <= L and n >= 2 * L + 2 and coef:
        pred = _recurrence_extend(terms[:L], coef, n - L + k_next)
        if pred[:n] == terms:
            formula = "a(n) = " + " + ".join(
                (f"({c})·a(n−{i+1})" if c not in (1, -1) else
                 ("a(n−%d)" % (i + 1)) if c == 1 else ("−a(n−%d)" % (i + 1)))
                for i, c in enumerate(coef) if c != 0)
            return Hypothesis("recurrence", formula, pred[n:],
                              {"order": L, "coef": [str(c) for c in coef], "method": "BM"},
                              verified=True, matched=n)
    return None


def _check_known(terms, k_next=5) -> Hypothesis | None:
    n = len(terms)
    matches = []
    for seq in KNOWN_SEQUENCES:
        db = seq["terms"]
        m = min(n, len(db))
        if m < 3:
            continue
        # probar alineaciones: terms[i] = db[i + offset]
        for offset in (0, 1, 2):
            ok = all(0 <= i + offset < len(db) and Fraction(db[i + offset]) == terms[i]
                     for i in range(n))
            if ok:
                matches.append((seq, offset, m))
                break
    if not matches:
        return None
    # preferir el match con más términos dados
    seq, offset, m = max(matches, key=lambda t: (t[2], -t[1]))
    db = seq["terms"]
    start = n + offset
    if start < len(db):
        nxt = [Fraction(db[i]) for i in range(start, min(start + k_next, len(db)))]
    else:
        nxt = _extend_known(seq, start)
    formula = f"{seq['name']} ({seq['id']}): {seq['formula'] or 'lista de la DB'}"
    return Hypothesis("known", formula, nxt,
                      {"oeis": seq["id"], "name": seq["name"], "offset": offset},
                      verified=True, matched=n)


def _extend_known(seq, start_index):
    """Extiende más allá de la DB usando generadores cerrados cuando existen."""
    fid = seq["id"]
    try:
        gen = {
            "A000045": _fib,
            "A000032": _lucas,
            "A000079": lambda i: 2**i,
            "A000225": lambda i: 2**i - 1,
            "A057732": lambda i: 2**i + 1,
            "A000027": lambda i: i + 1,
            "A001477": lambda i: i,
            "A005843": lambda i: 2 * i,
            "A005408": lambda i: 2 * i + 1,
            "A000290": lambda i: i * i,
            "A000578": lambda i: i**3,
            "A000217": lambda i: i * (i + 1) // 2,
            "A000142": lambda i: math.factorial(i),
            "A000108": lambda i: math.comb(2 * i, i) // (i + 1),
            "A000292": lambda i: i * (i + 1) * (i + 2) // 6,
            "A000330": lambda i: i * (i + 1) * (2 * i + 1) // 6,
            "A000326": lambda i: i * (3 * i - 1) // 2,
            "A000384": lambda i: i * (2 * i - 1),
            "A000096": lambda i: i * i - 1,
            "A002522": lambda i: i * i + 1,
            "A000351": lambda i: 4**i,
            "A000244": lambda i: 3**i,
            "A002275": lambda i: (10**i - 1) // 9 if i else 0,
            "A002283": lambda i: 10**i - 1,
            "A000312": lambda i: i**i,
            "A001045": None,  # recurrencia: no extender aquí
        }.get(fid, "missing")
        if gen == "missing" or gen is None:
            return []
        return [Fraction(gen(i)) for i in range(start_index, start_index + 5)]
    except Exception:  # noqa: BLE001
        return []


def _check_interleaved(terms, k_next=5) -> Hypothesis | None:
    n = len(terms)
    if n < 6:
        return None
    evens, odds = terms[0::2], terms[1::2]
    if len(evens) < 3 or len(odds) < 3:
        return None
    he = analyze_sequence(evens, depth=1)
    ho = analyze_sequence(odds, depth=1)
    if not he or not ho:
        return None
    he, ho = he[0], ho[0]
    if not he.next_terms or not ho.next_terms:
        return None
    # predecir siguientes términos alternando
    nxt = []
    ei = oi = 0
    total = min(k_next, len(he.next_terms) + len(ho.next_terms))
    # los siguientes nterms: posiciones impares/pares alternadas
    pos = n
    while len(nxt) < total:
        if pos % 2 == 0:
            if ei >= len(he.next_terms):
                break
            nxt.append(he.next_terms[ei]); ei += 1
        else:
            if oi >= len(ho.next_terms):
                break
            nxt.append(ho.next_terms[oi]); oi += 1
        pos += 1
    # verificar: reconstruir términos dados con ambas fórmulas
    if not nxt:
        return None
    formula = f"intercalada: pares→({he.formula}) · impares→({ho.formula})"
    return Hypothesis("interleaved", formula, nxt,
                      {"even": he.kind, "odd": ho.kind}, verified=True, matched=n)


def _check_sign_alternating(terms, k_next=5) -> Hypothesis | None:
    """a(n) = (−1)^(n+flip) · b(n) con b(n) ≥ 0 analizable."""
    n = len(terms)
    if n < 4:
        return None
    if not any(terms[i] * terms[i + 1] < 0 for i in range(n - 1)):
        return None  # sin cambio de signo: cubierto por otros checks
    for flip in (0, 1):
        base = [terms[i] * (-1) ** (i + flip) for i in range(n)]
        if not all(t >= 0 for t in base):
            continue
        sub = analyze_sequence(base, depth=1)
        for h in sub:
            if not h.next_terms:
                continue
            nxt = [Fraction((-1) ** (n + k + flip) * t)
                   for k, t in enumerate(h.next_terms)]
            return Hypothesis("alternating",
                              f"(−1)^(n+{flip}) · [{h.formula}]",
                              nxt, {"flip": flip, "base": h.kind},
                              verified=True, matched=n)
    return None


def _check_concatenation(terms) -> Hypothesis | None:
    """1, 12, 123, 1234... o 1, 21, 321... (concatenación decreciente) etc."""
    n = len(terms)
    if n < 3:
        return None
    def concat_inc(k):
        return int("".join(str(i) for i in range(1, k + 1)))
    if all(terms[i] == concat_inc(i + 1) for i in range(min(n, 9))):
        nxt = [concat_inc(n + i) for i in range(1, 4)]
        return Hypothesis("concatenation", "a(n)=concatenación de 1..n", nxt, {},
                          verified=True, matched=n)
    def concat_dec(k):
        return int("".join(str(i) for i in range(k, 0, -1)))
    if all(terms[i] == concat_dec(i + 1) for i in range(min(n, 9))):
        nxt = [concat_dec(n + i) for i in range(1, 4)]
        return Hypothesis("concatenation", "a(n)=concatenación de n..1", nxt, {},
                          verified=True, matched=n)
    return None


def _check_power_law(terms, k_next=5) -> Hypothesis | None:
    """a(n) = a·n^p + b (ajuste con 3 parámetros vía diferencias de log si es posible)."""
    n = len(terms)
    if n < 5:
        return None
    # probar p ∈ {2, 3} con residuo exacto vía diferencias de segundo/tercer orden
    for p in (2, 3):
        diffs = [Fraction(terms[i]) - Fraction(p) * i**p for i in range(n)]
        # ¿diffs es aritmética o geométrica simple?
        h = _check_arithmetic(diffs, k_next=1) or _check_geometric(diffs, k_next=1)
        if h and h.verified:
            c = diffs[0]
            # reconstruir: a(n) = p·n^p + (aritmética con diferencia d)
            d = h.params.get("d", 0)
            pred = [Fraction(p) * i**p + (c + d * (i - 1)) for i in range(1, n + 1)]
            if pred == terms:
                nxt = [Fraction(p) * i**p + (c + d * (i - 1)) for i in range(n + 1, n + k_next + 1)]
                return Hypothesis("power_law", f"a(n) = {p}·n^{p} + aritmética(d={d})",
                                  nxt, {"p": p}, verified=True, matched=n)
    return None


# ---------------------------------------------------------------------- #
# API principal
# ---------------------------------------------------------------------- #

def analyze_sequence(text_or_terms, depth: int = 0, k_next: int = 5) -> list[Hypothesis]:
    """Analiza una secuencia y devuelve hipótesis verificadas ordenadas."""
    if isinstance(text_or_terms, str):
        terms = parse_sequence_text(text_or_terms)
    else:
        terms = _to_fraction_list(text_or_terms)
    if len(terms) < 2:
        return []
    if depth > 0:
        k_next = 2
    results: list[Hypothesis] = []
    checks = [
        lambda: _check_known(terms, k_next),
        lambda: _check_arithmetic(terms, k_next),
        lambda: _check_geometric(terms, k_next),
        lambda: _check_polynomial(terms, k_next),
        lambda: _check_recurrence(terms, k_next),
        lambda: _check_periodic(terms),
        lambda: _check_concatenation(terms),
        lambda: _check_power_law(terms, k_next),
        (lambda: _check_interleaved(terms, k_next)) if depth == 0 else (lambda: None),
        (lambda: _check_sign_alternating(terms, k_next)) if depth == 0 else (lambda: None),
    ]
    for fn in checks:
        try:
            h = fn()
        except Exception:  # noqa: BLE001
            h = None
        if h is not None and h.verified and (h.next_terms or h.kind == "known"):
            results.append(h)
    # orden: conocidas > aritm/geo simples > polinómicas > recurrencias > resto
    prio = {"known": 0, "arithmetic": 1, "geometric": 1, "polynomial": 2,
            "concatenation": 2, "power_law": 2, "recurrence": 3, "periodic": 4,
            "interleaved": 5, "alternating": 5}
    results.sort(key=lambda h: (prio.get(h.kind, 6), -h.matched))
    # deduplicar por fórmula
    seen, out = set(), []
    for h in results:
        key = h.formula
        if key in seen:
            continue
        seen.add(key)
        out.append(h)
    return out
