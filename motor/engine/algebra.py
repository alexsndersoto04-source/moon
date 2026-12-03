"""Álgebra del MOTOR: solución exacta de ecuaciones.

- Grado 1, 2: fórmula exacta con radicales simplificados (forma a+b√d).
- Grado 3: teorema de la raíz racional + Cardano (y forma trigonométrica
  en el caso irreducible de tres raíces reales).
- Grado 4: Ferrari (resolvente cúbica) + factorización en dos cuadráticas.
- Grado >= 5: raíces racionales + Durand-Kerner numérico verificado.
- Sistemas lineales: eliminación gaussiana exacta con Fraction, con
  solución paramétrica si hay variables libres.
- Diofánticas lineales (ax+by=c) vía gcd extendido.

Cada raíz lleva su verificación: sustitución exacta (racionales) o
residuo |P(z)| (irracionales/ complejas).
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass, field
from fractions import Fraction

from . import expr as X
from .numbers import egcd

# ---------------------------------------------------------------------- #
#  Radicales y formato
# ---------------------------------------------------------------------- #

def sqrt_exact(v):
    """sqrt de v: (exact_str|None, numeric). exact solo si el resultado es racional."""
    if isinstance(v, (int, Fraction)):
        f = Fraction(v)
        if f < 0:
            return None, cmath.sqrt(float(f))
        n, d = f.numerator, f.denominator
        rn, rd = math.isqrt(n), math.isqrt(d)
        if rn * rn == n and rd * rd == d:
            r = Fraction(rn, rd)
            return str(r), r
        return None, math.sqrt(float(f))
    if isinstance(v, complex):
        return None, cmath.sqrt(v)
    return None, math.sqrt(float(v))


def format_rational(v: Fraction) -> str:
    if v.denominator == 1:
        return str(v.numerator)
    return f"{v.numerator}/{v.denominator}"


def format_float(v, digits: int = 10) -> str:
    if isinstance(v, complex):
        return format_complex(v, digits)
    if v == int(v) and abs(v) < 1e15:
        return str(int(v))
    return f"{v:.{digits}g}"


def format_complex(z: complex, digits: int = 8) -> str:
    re, im = round(z.real, digits), round(z.imag, digits)
    if abs(im) < 1e-12:
        return format_float(z.real, digits)
    if abs(re) < 1e-12:
        return f"{im:+.8g}i"
    sign = "+" if im > 0 else "-"
    return f"{re:.8g} {sign} {abs(im):.8g}i"


def poly_eval_complex(coeffs, z: complex) -> complex:
    """Evalúa polinomio (índice=grado, coeficientes racionales) en z compleja."""
    acc = 0j
    for c in reversed(coeffs):
        acc = acc * z + complex(Fraction(c))
    return acc


# ---------------------------------------------------------------------- #
#  Raíces
# ---------------------------------------------------------------------- #

@dataclass
class Root:
    value: object              # Fraction (exacto) o float/complex
    exact: str | None = None   # representación simbólica si existe
    multiplicity: int = 1
    residual: float = 0.0      # |P(valor)| absoluto tras verificación
    residual_rel: float = 0.0  # residual normalizado por escala de coeficientes

    @property
    def is_rational(self) -> bool:
        return isinstance(self.value, Fraction)

    def numeric(self) -> complex:
        if isinstance(self.value, Fraction):
            return complex(float(self.value))
        if isinstance(self.value, complex):
            return self.value
        return complex(float(self.value))

    def display(self) -> str:
        if self.exact:
            return self.exact
        if isinstance(self.value, Fraction):
            return format_rational(self.value)
        return format_complex(self.numeric())

    def to_dict(self) -> dict:
        return {
            "value": (str(self.value) if isinstance(self.value, Fraction)
                      else format_complex(self.numeric())),
            "exact": self.exact,
            "multiplicity": self.multiplicity,
            "residual": self.residual,
            "residual_rel": self.residual_rel,
        }


def _verify_residuals(coeffs, roots) -> None:
    for r in roots:
        z = r.numeric()
        res = abs(poly_eval_complex(coeffs, z))
        az = abs(z)
        scale = max(1.0, sum(abs(float(c)) * az**i for i, c in enumerate(coeffs)))
        r.residual = res
        r.residual_rel = res / scale


def _dedup(roots, tol=1e-9) -> list[Root]:
    out: list[Root] = []
    for r in sorted(roots, key=lambda r: (round(r.numeric().real, 9), round(r.numeric().imag, 9))):
        dup = False
        for o in out:
            if abs(o.numeric() - r.numeric()) < tol * max(1.0, abs(r.numeric())):
                o.multiplicity += r.multiplicity
                dup = True
                break
        if not dup:
            out.append(r)
    return out


def _surd_string(P: int, Q: int, R: int, S: int) -> str:
    """Forma (P + Q√R)/S con R libre de cuadrados, reducida por gcd. Q lleva signo."""
    if S < 0:
        P, Q, S = -P, -Q, -S
    g = math.gcd(math.gcd(abs(P), abs(Q)), abs(S)) or 1
    P, Q, S = P // g, Q // g, S // g
    if R == 1:
        num = str(P + Q)
        return num if S == 1 else f"({num}) / ({S})"
    q = abs(Q)
    qs = f"√{R}" if q == 1 else f"{q}√{R}"
    if Q < 0:
        core = f"{P} - {qs}" if P > 0 else (f"-{qs}" if P == 0 else f"({P}) - {qs}")
    else:
        core = qs if P == 0 else f"{P} + {qs}"
    return core if S == 1 else f"({core}) / ({S})"


def _quadratic_surd_form(a: Fraction, b: Fraction, D: Fraction, sign: int) -> str | None:
    """Raíces de ax²+bx+c=0 con D=b²-4ac no cuadrado perfecto: (P±Q√R)/S.
    Devuelve None si D es demasiado grande para factorizar de forma segura."""
    n, d = D.numerator, D.denominator
    K = n * d                      # sqrt(D) = sqrt(K)/d
    if K > 10**12:
        return None                # formas exactas inviables; usar numérica
    rem, mul = K, 1
    p = 2
    while p * p <= rem:
        while rem % (p * p) == 0:
            rem //= p * p
            mul *= p
        p += 1
    # raíz = (-b ± sqrt(K)/d) / (2a) = (-b*d ± mul*sqrt(rem)) / (2a*d)
    nb, db = Fraction(-b).numerator, Fraction(-b).denominator
    na, da = Fraction(a).numerator, Fraction(a).denominator
    P = nb * d * da
    Q = mul * db * da
    S = 2 * na * d * db
    return _surd_string(P, sign * Q, rem, S)


def solve_linear(a: Fraction, b: Fraction) -> list[Root]:
    """ax + b = 0."""
    if a == 0:
        return []
    x = -b / a
    return [Root(x, exact=format_rational(x))]


def solve_quadratic(a: Fraction, b: Fraction, c: Fraction) -> list[Root]:
    """ax² + bx + c = 0 exacta."""
    if a == 0:
        return solve_linear(b, c)
    D = b * b - 4 * a * c
    roots: list[Root] = []
    if D == 0:
        x = -b / (2 * a)
        roots.append(Root(x, exact=format_rational(x)))
        roots[-1].multiplicity = 2
    else:
        for sign in (+1, -1):
            if D > 0:
                num = math.sqrt(float(D))
                val = (float(Fraction(-b)) + sign * num) / (2 * float(a))
                fr = Fraction(val).limit_denominator(10**12)
                if abs(float(fr) - val) <= 1e-9 * max(1.0, abs(val)) and a * fr * fr + b * fr + c == 0:
                    roots.append(Root(fr, exact=format_rational(fr)))
                else:
                    roots.append(Root(complex(val), exact=_quadratic_surd_form(a, b, D, sign)))
            else:
                re = float(Fraction(-b)) / (2 * float(a))
                im = math.sqrt(float(-D)) / (2 * abs(float(a)))
                roots.append(Root(complex(re, sign * im),
                                  exact=_complex_surd_form(a, b, D, sign)))
    return _dedup(roots)


def _complex_surd_form(a: Fraction, b: Fraction, D: Fraction, sign: int) -> str | None:
    n, d = (-D).numerator, (-D).denominator
    K = n * d
    if K > 10**12:
        return None                # demasiado grande para factorizar seguro
    rem, mul = K, 1
    p = 2
    while p * p <= rem:
        while rem % (p * p) == 0:
            rem //= p * p
            mul *= p
        p += 1
    nb, db = Fraction(-b).numerator, Fraction(-b).denominator
    na, da = Fraction(a).numerator, Fraction(a).denominator
    P = nb * d * da
    Q = mul * db * da
    S = 2 * na * d * db
    if S < 0:
        P, Q, S = -P, -Q, -S
    g = math.gcd(math.gcd(abs(P), Q), S) or 1
    P, Q, S = P // g, Q // g, S // g
    if rem == 1:
        surd = str(Q)
    else:
        surd = f"√{rem}" if Q == 1 else f"{Q}√{rem}"
    imag = surd + "i"
    if P == 0:
        core = imag if sign > 0 else f"-{imag}"
    else:
        core = f"{P} + {imag}" if sign > 0 else f"{P} - {imag}"
    return core if S == 1 else f"({core}) / ({S})"


# ---------------------------------------------------------------------- #
# grado 3 y 4
# ---------------------------------------------------------------------- #

def _cbrt(v: float) -> float:
    return math.copysign(abs(v) ** (1.0 / 3.0), v)


def _check_monic_cubic(x: Fraction, b: Fraction, c: Fraction, d: Fraction) -> bool:
    return x**3 + b * x**2 + c * x + d == 0


def _add_real(roots: list[Root], xval: float, b: Fraction, c: Fraction, d: Fraction) -> None:
    fr = Fraction(xval).limit_denominator(10**9)
    if _check_monic_cubic(fr, b, c, d):
        roots.append(Root(fr, exact=format_rational(fr)))
    else:
        # raíz real irracional: no se descarta, se añade numéricamente
        roots.append(Root(complex(float(xval))))


def solve_cubic(a: Fraction, b: Fraction, c: Fraction, d: Fraction) -> list[Root]:
    """ax³+bx²+cx+d=0: raíces racionales exactas + Cardano/trigonométrica."""
    poly = [d, c, b, a]
    roots = _strip_rational_roots(poly)
    remaining = _deflated(poly, roots)
    deg = X.poly_degree(remaining)
    if deg == 2:
        roots += solve_quadratic(remaining[2], remaining[1], remaining[0])
    elif deg == 1:
        roots += solve_linear(remaining[1], remaining[0])
    elif deg == 3:
        lead = remaining[3]
        roots += _cardano(remaining[2] / lead, remaining[1] / lead, remaining[0] / lead)
    roots = _dedup(roots)
    _verify_residuals(poly, roots)
    return roots


def _strip_rational_roots(poly) -> list[Root]:
    out = []
    for r in _rational_roots(poly):
        out.append(Root(r, exact=format_rational(r)))
    return out


def _deflated(poly, rational_roots: list[Root]):
    rem = list(poly)
    for r in rational_roots:
        q, res = X.poly_divmod(rem, [Fraction(-r.value), Fraction(1)])
        if res == [Fraction(0)]:
            rem = q
    return rem


def _cardano(b, c, d) -> list[Root]:
    """Cúbica mónica x³+bx²+cx+d=0 con Cardano (coeficientes racionales)."""
    bm, cm, dm = Fraction(b), Fraction(c), Fraction(d)
    p = cm - bm * bm / 3
    q = 2 * bm**3 / 27 - bm * cm / 3 + dm
    shift = -bm / 3
    roots: list[Root] = []
    disc = (q / 2) ** 2 + (p / 3) ** 3
    if disc > 0:
        sq = math.sqrt(float(disc))
        u = _cbrt(-float(q) / 2 + sq)
        v = _cbrt(-float(q) / 2 - sq)
        _add_real(roots, u + v + float(shift), bm, cm, dm)
        re = -(u + v) / 2
        im = abs(u - v) * math.sqrt(3) / 2
        roots.append(Root(complex(float(shift) + re, im)))
        roots.append(Root(complex(float(shift) + re, -im)))
    elif disc == 0:
        if p == 0 and q == 0:
            x = shift
            roots.append(Root(x, exact=format_rational(x)))
            roots[-1].multiplicity = 3
        else:
            u = _cbrt(-float(q) / 2)
            _add_real(roots, 2 * u + float(shift), bm, cm, dm)
            _add_real(roots, -u + float(shift), bm, cm, dm)
            _add_real(roots, -u + float(shift), bm, cm, dm)  # raíz doble
    else:
        r = math.sqrt(float(-(p**3) / 27))
        phi = math.acos(max(-1.0, min(1.0, (-float(q) / 2) / r)))
        m = 2 * math.sqrt(float(-p / 3))
        for k in range(3):
            t = m * math.cos((phi + 2 * math.pi * k) / 3)
            _add_real(roots, t + float(shift), bm, cm, dm)
    return roots


def solve_quartic(a: Fraction, b: Fraction, c: Fraction, d: Fraction, e: Fraction) -> list[Root]:
    """ax⁴+bx³+cx²+dx+e=0 vía Ferrari; exacta cuando las raíces son racionales."""
    poly = [e, d, c, b, a]
    roots = _strip_rational_roots(poly)
    remaining = _deflated(poly, roots)
    deg = X.poly_degree(remaining)
    if deg >= 2:
        for r in _ferrari(remaining):
            roots.append(_snap_root(r, remaining))
    elif deg == 1:
        roots += solve_linear(remaining[1], remaining[0])
    roots = _dedup(roots)
    _verify_residuals(poly, roots)
    return roots


def _snap_root(r: Root, poly) -> Root:
    """Si la raíz numérica es un racional exacto de `poly`, normalízala."""
    if r.is_rational or abs(r.numeric().imag) > 1e-10:
        return r
    fr = Fraction(r.numeric().real).limit_denominator(10**9)
    if X.poly_eval(poly, fr) == 0:
        return Root(fr, exact=format_rational(fr))
    return r


def _ferrari(coeffs) -> list[Root]:
    deg = X.poly_degree(coeffs)
    if deg == 2:
        return solve_quadratic(coeffs[2], coeffs[1], coeffs[0])
    if deg == 3:
        lead = coeffs[3]
        return _cardano(coeffs[2] / lead, coeffs[1] / lead, coeffs[0] / lead)
    if deg != 4:
        raise ValueError("Ferrari solo para grado <= 4")
    c4, c3, c2, c1, c0 = (Fraction(coeffs[i]) for i in (4, 3, 2, 1, 0))
    # mónica y sustitución x = t - c3/(4c4)
    c4, c3, c2, c1, c0 = (v / c4 for v in (c4, c3, c2, c1, c0))
    p = c2 - 3 * c3**2 / 8
    q = c3**3 / 8 - c3 * c2 / 2 + c1
    r = -3 * c3**4 / 256 + c3**2 * c2 / 16 - c3 * c1 / 4 + c0
    shift = -c3 / 4
    roots: list[Root] = []
    if q == 0:
        # bicuadrada: t⁴ + p·t² + r = 0 → s = t² resuelve s² + p·s + r = 0
        for zs in solve_quadratic(Fraction(1), p, r):
            z = zs.numeric()
            if zs.is_rational and z.real >= 0:
                fr = Fraction(z.real)
                sr = math.isqrt(fr.numerator) if fr.denominator == 1 else None
                if fr.denominator == 1 and sr is not None and sr * sr == fr.numerator:
                    roots.append(_shift_root(Root(Fraction(sr)), shift))
                    roots.append(_shift_root(Root(Fraction(-sr)), shift))
                    continue
            for sgn in (+1, -1):
                t = sgn * cmath.sqrt(z)
                roots.append(_shift_root_complex(Root(complex(t)), shift))
        return _dedup(roots)
    # resolvente cúbica: s³ + 2p s² + (p²-4r) s - q² = 0  (s = u²)
    resolvent = [-q * q, p * p - 4 * r, 2 * p, Fraction(1)]
    s0 = None
    for cand in _rational_roots(resolvent):
        if cand > 0:
            _, rem = X.poly_divmod(resolvent, [Fraction(-cand), Fraction(1)])
            if rem == [Fraction(0)]:
                s0 = cand
                break
    if s0 is None:
        for rt in _numerical_roots(resolvent):
            z = rt.numeric()
            if abs(z.imag) < 1e-9 and z.real > 0:
                s0 = Fraction(z.real).limit_denominator(10**9)
                break
    if s0 is None or s0 == 0:
        return _numerical_roots(coeffs, allow_exact4=False)
    u = math.sqrt(float(s0))
    v = (float(p) + float(s0) - float(q) / u) / 2
    w = (float(p) + float(s0) + float(q) / u) / 2
    for (B, C) in ((u, v), (-u, w)):
        for rt in solve_quadratic(Fraction(1), Fraction(B).limit_denominator(10**15),
                                  Fraction(C).limit_denominator(10**15)):
            roots.append(_shift_root_complex(rt, shift))
    return roots


def _shift_root(rt: Root, shift: Fraction) -> Root:
    if rt.is_rational:
        x = rt.value + shift
        return Root(x, exact=format_rational(x))
    return Root(rt.numeric() + complex(shift))


def _shift_root_complex(rt: Root, shift: Fraction) -> Root:
    z = rt.numeric() + complex(shift)
    if abs(z.imag) < 1e-12:
        fr = Fraction(z.real).limit_denominator(10**12)
        return Root(z)
    return Root(z)


# ---------------------------------------------------------------------- #
#  Raíces racionales y numéricas generales
# ---------------------------------------------------------------------- #

def _rational_roots(coeffs) -> list[Fraction]:
    """Teorema de la raíz racional (coeffs en orden índice=grado)."""
    p = X.poly_trim(coeffs)
    deg = X.poly_degree(p)
    if deg <= 0:
        return []
    den_lcm = 1
    for c in p:
        den_lcm = den_lcm * c.denominator // math.gcd(den_lcm, c.denominator)
    ints = [int(c * den_lcm) for c in p]
    a0, an = abs(ints[0]), abs(ints[-1])
    out: list[Fraction] = []
    if a0 == 0:
        out.append(Fraction(0))
        return out
    divs_a0 = _divisors_of(a0)
    divs_an = _divisors_of(an)
    for pp in divs_a0:
        for qq in divs_an:
            for sign in (+1, -1):
                c = Fraction(sign * pp, qq)
                if X.poly_eval(p, c) == 0:
                    out.append(c)
    return sorted(set(out))


def _divisors_of(n: int, limit: int = 200000) -> list[int]:
    n = abs(n)
    if n == 0:
        return [1]
    out = set()
    for i in range(1, min(limit, int(math.isqrt(n))) + 1):
        if n % i == 0:
            out.add(i)
            out.add(n // i)
    return sorted(out)


def _binomial_roots(p) -> list[Root] | None:
    """Camino exacto para x^n − a = 0 (y múltiplos racionales): raíces a^(1/n)·ω^k."""
    nz = [i for i, c in enumerate(p) if c != 0]
    if len(nz) != 2:
        return None
    c0, cn = nz
    if cn != len(p) - 1 or c0 >= cn:
        return None
    if cn == 1:
        return solve_linear(p[1], p[0])
    a = -p[0] / p[cn]  # x^n = a
    a_c = complex(float(a))
    base = abs(a_c) ** (1.0 / cn)
    ang = (cmath.phase(a_c) if a_c != 0 else 0.0) / cn
    if a_c.real == 0 and a_c.imag == 0:
        return None
    roots = []
    for k in range(cn):
        th = ang + 2 * math.pi * k / cn
        roots.append(Root(complex(base * math.cos(th), base * math.sin(th))))
    return roots


def _aberth(monic, dmonic, deg, init, iters=600, cap=None) -> list[complex] | None:
    """Método de Aberth-Ehrlich con amortiguación. monic en orden grado→constante."""
    if cap is None:
        cap = max(2.0, max(abs(z) for z in init) / 3.0)
    roots = list(init)
    for _ in range(iters):
        delta = 0.0
        new = list(roots)
        for i in range(deg):
            zi = roots[i]
            u = _polyval(monic, zi)
            dp = _polyval(dmonic, zi)
            if abs(dp) < 1e-300:
                u = 1e-16 + 0j
            else:
                u = u / dp
            corr = 0j
            ok = True
            for j in range(deg):
                if i != j:
                    dz = zi - roots[j]
                    if abs(dz) < 1e-300:
                        ok = False
                        break
                    corr += 1.0 / dz
            if not ok:
                return None
            denom = 1.0 - u * corr
            if abs(denom) < 1e-300:
                return None
            step = u / denom
            if not (math.isfinite(step.real) and math.isfinite(step.imag)):
                return None
            mag = abs(step)
            if mag > cap:
                step *= cap / mag
                mag = cap
            new[i] = zi - step
            delta = max(delta, mag)
        roots = new
        if delta < 1e-16:
            break
    return roots


def _newton_polish(monic, dmonic, z: complex, iters=40) -> complex:
    for _ in range(iters):
        dp = _polyval(dmonic, z)
        if abs(dp) < 1e-300:
            break
        step = _polyval(monic, z) / dp
        if not (math.isfinite(step.real) and math.isfinite(step.imag)):
            break
        z = z - step
        if abs(step) < 1e-17:
            break
    return z


def _numerical_roots(coeffs, allow_exact4: bool = True) -> list[Root]:
    """Raíces de un polinomio restante: exacto cuando se puede (grado ≤4 con
   Cardano/Ferrari) y Aberth-Ehrlich multi-inicial como respaldo general."""
    p = X.poly_trim(coeffs)
    deg = X.poly_degree(p)
    if deg <= 0:
        return []
    if deg == 1:
        return solve_linear(p[1], p[0])
    if deg == 2:
        return solve_quadratic(p[2], p[1], p[0])
    if deg == 3:
        return solve_cubic(p[3], p[2], p[1], p[0])
    if deg == 4 and allow_exact4:
        return solve_quartic(p[4], p[3], p[2], p[1], p[0])
    binom = _binomial_roots(p)
    if binom is not None:
        return binom
    lead = complex(float(p[deg]))
    monic = [complex(float(c)) / lead for c in reversed(p)]  # grado→constante
    # derivada: monic[:-1] sin el término constante, coef *= exponente
    dmonic = [c * (len(monic) - 1 - i) for i, c in enumerate(monic[:-1])]
    # radios iniciales: media geométrica de |raíces| = |a0/an|^(1/n), y alternativas
    cauchy = 1.0 + max((abs(complex(float(c))) / abs(lead) for c in p[:deg]), default=1.0)
    prod = abs(p[0]) / abs(lead) if p[0] != 0 else 1e-9
    rg = max(prod ** (1.0 / deg), 1e-6)
    radii = []
    for cand in (rg, 2.0 * rg, 0.5 * rg, 4.0 * rg, min(cauchy, 16.0 * rg), cauchy):
        if cand > 1e-9 and all(abs(cand - r) > 1e-9 * max(1.0, cand) for r in radii):
            radii.append(cand)
    best = None
    best_err = float("inf")
    for radius in radii:
        inits = [
            [radius * cmath.exp(2j * math.pi * (k + 0.5) / deg) for k in range(deg)],
            [radius * (0.4 + 0.9j) ** k for k in range(deg)],
        ]
        for init in inits:
            # cap = cota de Cauchy (todas |raíces| ≤ cauchy): pasos legítimos
            # nunca se recortan; el recorte solo frena divergencias
            roots = _aberth(monic, dmonic, deg, init,
                            cap=max(2.0, min(cauchy, 64.0)))
            if roots is None:
                continue
            roots = [_newton_polish(monic, dmonic, z) for z in roots]
            err = max(abs(_polyval(monic, z)) for z in roots)
            if err < best_err:
                best_err, best = err, roots
            if best_err < 1e-14:
                break
        if best_err < 1e-14:
            break
    if best is None:
        raise ValueError("no se pudieron calcular las raíces numéricas (grado>=5 sin forma cerrada)")
    out: list[Root] = []
    for z in best:
        z = complex(z.real, z.imag)
        if abs(z.imag) < 1e-9:
            fr = Fraction(z.real).limit_denominator(10**9)
            if X.poly_eval(p, fr) == 0:
                out.append(Root(fr))
                continue
        out.append(Root(z))
    return _dedup(out, tol=1e-7)


def _polyval(monic_high_first, z: complex) -> complex:
    acc = 0j
    for c in monic_high_first:
        acc = acc * z + c
    return acc


def solve_polynomial(coeffs, var: str = "x") -> list[Root]:
    """Resuelve P(var)=0. coeffs en orden índice=grado."""
    p = X.poly_trim(coeffs)
    deg = X.poly_degree(p)
    if deg < 0:
        return []
    if deg == 1:
        roots = solve_linear(p[1], p[0])
    elif deg == 2:
        roots = solve_quadratic(p[2], p[1], p[0])
    elif deg == 3:
        roots = solve_cubic(p[3], p[2], p[1], p[0])
    elif deg == 4:
        roots = solve_quartic(p[4], p[3], p[2], p[1], p[0])
    else:
        roots = _strip_rational_roots(p)
        rem = _deflated(p, roots)
        if X.poly_degree(rem) >= 1:
            roots += _numerical_roots(rem)
        roots = _dedup(roots)
    _verify_residuals(p, roots)
    return roots


def polynomial_from_roots(roots) -> list[Fraction]:
    """Polinomio mónico exacto con las raíces dadas (orden índice=grado)."""
    p = [Fraction(1)]
    for r in roots:
        fr = r if isinstance(r, Fraction) else Fraction(str(r))
        p = X.poly_mul(p, [Fraction(-fr), Fraction(1)])
    return p


# ---------------------------------------------------------------------- #
#  Sistemas lineales
# ---------------------------------------------------------------------- #

@dataclass
class SystemSolution:
    status: str  # "unique" | "infinite" | "inconsistent"
    solution: dict = field(default_factory=dict)  # var -> Fraction o dict {"base":F, "deps":{var:F}}
    params: list = field(default_factory=list)
    equations: list = field(default_factory=list)

    def display_solution(self) -> dict:
        out = {}
        for v, s in self.solution.items():
            if isinstance(s, dict):
                terms = []
                for dv, coef in sorted(s["deps"].items()):
                    pname = "t" + str(self.params.index(dv))
                    cs = format_rational(abs(coef))
                    if coef == 1:
                        cs = ""
                    elif coef == -1:
                        cs = "-"
                    else:
                        cs = format_rational(coef) + "*"
                    terms.append(f"{cs}{pname}")
                base = format_rational(s["base"])
                expr = base
                for t in terms:
                    if t.startswith("-"):
                        expr += f" - {t[1:]}"
                    else:
                        expr += f" + {t}"
                out[v] = expr
            else:
                out[v] = format_rational(s)
        return out


def solve_linear_system(rows: list[tuple[dict, Fraction]], variables: list[str]) -> SystemSolution:
    """rows: [(coef por variable, RHS)] — ecuación: Σ coef·v = RHS. Gauss-Jordan exacto."""
    vars_ = sorted(variables)
    m = len(vars_)
    n = len(rows)
    A = []
    for coef, rhs in rows:
        A.append([Fraction(coef.get(v, 0)) for v in vars_] + [Fraction(rhs)])
    pivot_row = 0
    where = [-1] * m
    for col in range(m):
        piv = None
        for r in range(pivot_row, n):
            if A[r][col] != 0:
                piv = r
                break
        if piv is None:
            continue
        A[pivot_row], A[piv] = A[piv], A[pivot_row]
        pr = A[pivot_row][col]
        A[pivot_row] = [v / pr for v in A[pivot_row]]
        for r in range(n):
            if r != pivot_row and A[r][col] != 0:
                f = A[r][col]
                A[r] = [a - f * b for a, b in zip(A[r], A[pivot_row])]
        where[col] = pivot_row
        pivot_row += 1
    for r in range(n):
        if all(A[r][c] == 0 for c in range(m)) and A[r][m] != 0:
            return SystemSolution("inconsistent")
    free = [vars_[c] for c in range(m) if where[c] == -1]
    sol: dict = {}
    for c in range(m):
        v = vars_[c]
        if where[c] == -1:
            continue
        r = where[c]
        base = A[r][m]
        deps = {vars_[f]: A[r][f] for f in range(m) if where[f] == -1 and A[r][f] != 0}
        if deps:
            # v = base - Σ A[r][f]·t_f  → deps con signo incluido
            sol[v] = {"base": base, "deps": {k: -val for k, val in deps.items()}}
        else:
            sol[v] = base
    if free:
        return SystemSolution("infinite", solution=sol, params=free)
    return SystemSolution("unique", solution=sol)


def linear_diophantine(a: int, b: int, c: int):
    """ax + by = c → (x0, y0, paso_x, paso_y) o None si no hay solución."""
    g, x, y = egcd(a, b)
    if g == 0:
        return None
    if c % g != 0:
        return None
    k = c // g
    return (x * k, y * k, b // g, -(a // g))


# ---------------------------------------------------------------------- #
#  Ecuación completa: detección y resolución
# ---------------------------------------------------------------------- #

def detect_variables(text: str) -> list[str]:
    import re as _re
    names = set(_re.findall(r"[A-Za-z][A-Za-z0-9_]*", text))
    return sorted(n.lower() for n in names
                  if n.lower() not in X.FUNCTIONS and n.lower() not in X.CONSTS)


def solve_equation_text(text: str, var: str | None = None) -> dict:
    """Resuelve ecuación/sistema y devuelve resultado estructurado + verificación."""
    text = text.strip().strip(";")
    if not text:
        raise X.ExprSyntaxError("Ecuación vacía")

    parts = [p.strip() for p in text.replace("\n", ";").split(";") if p.strip()]
    if len(parts) > 1:
        return _solve_linear_system_text(parts)

    part = parts[0]
    if "=" not in part:
        raise X.ExprSyntaxError("Se esperaba una ecuación con '='")
    vars_ = [v for v in detect_variables(part) if len(v) <= 3]
    if not vars_:
        raise X.ExprSyntaxError("La ecuación no contiene variables")
    if len(vars_) > 1:
        try:
            return _solve_linear_system_text([part])
        except X.ExprSyntaxError:
            raise X.ExprSyntaxError(
                f"Ecuación no lineal con varias variables: {vars_}. "
                f"Fija una incógnita (p. ej. --var {vars_[0]}) o divide el sistema "
                f"en ecuaciones lineales separadas por ';'"
            )
    chosen = var if var in vars_ else vars_[0]

    num, den = X.parse_equation_poly(part, chosen)
    if num == [Fraction(0)]:
        return {
            "kind": "identity", "variable": chosen, "roots": [],
            "verification": {"ok": den == [Fraction(0)], "note": "identidad 0=0"},
            "poly": "0",
        }
    roots = solve_polynomial(num)
    # filtrar polos de ecuaciones racionales (denominador no constante)
    if X.poly_degree(X.poly_trim(den)) >= 1:
        good = []
        for r in roots:
            dv = poly_eval_complex(den, r.numeric())
            if abs(dv) > 1e-9:
                good.append(r)
        roots = good
    verif = _verify_equation_roots(part, chosen, roots, num)
    return {
        "kind": "equation",
        "variable": chosen,
        "roots": [r.to_dict() for r in roots],
        "verification": verif,
        "poly": X.poly_to_str(num),
    }


def _verify_equation_roots(text: str, var: str, roots: list[Root], num) -> dict:
    lhs_s, rhs_s = X.split_equation(text)
    checks = []
    all_ok = bool(roots)
    for r in roots:
        if isinstance(r.value, Fraction):
            try:
                lhs = X.evaluate(lhs_s, {var: r.value})
                rhs = X.evaluate(rhs_s, {var: r.value})
                diff = lhs - rhs if isinstance(lhs, type(rhs)) else Fraction(lhs) - Fraction(rhs)
                ok = (diff == 0) if isinstance(diff, Fraction) else abs(diff) < 1e-9
                checks.append({"root": r.display(), "exact": ok,
                               "lhs": _fmt(lhs), "rhs": _fmt(rhs)})
            except Exception as exc:  # noqa: BLE001
                checks.append({"root": r.display(), "exact": None, "error": str(exc)})
                ok = r.residual_rel < 1e-9
        else:
            ok = r.residual_rel < 1e-9
            checks.append({"root": r.display(), "exact": None,
                           "residual": r.residual, "residual_rel": r.residual_rel})
        all_ok = all_ok and ok
    return {"ok": all_ok, "checks": checks}


def _fmt(v) -> str:
    if isinstance(v, (Fraction, int)):
        return format_rational(Fraction(v))
    return format_float(v)


def _solve_linear_system_text(parts: list[str]) -> dict:
    rows, variables = [], set()
    for part in parts:
        if "=" not in part:
            raise X.ExprSyntaxError(f"Ecuación sin '=': {part}")
        lhs_s, rhs_s = part.split("=", 1)
        cl, kl = _linear_form(lhs_s.strip(), variables)
        cr, kr = _linear_form(rhs_s.strip(), variables)
        coef = {}
        for v in set(cl) | set(cr):
            d = cl.get(v, Fraction(0)) - cr.get(v, Fraction(0))
            if d != 0:
                coef[v] = d
        rows.append((coef, kr - kl))
    if not rows or not variables:
        raise X.ExprSyntaxError("No se detectaron variables en el sistema")
    sol = solve_linear_system(rows, sorted(variables))
    if sol.status == "inconsistent":
        return {"kind": "system", "status": "inconsistent", "solution": {},
                "verification": {"ok": False, "reason": "sistema inconsistente (0 = k ≠ 0)"}}
    out = {"kind": "system", "status": sol.status, "variables": sorted(variables)}
    if sol.status == "unique":
        checks = []
        for (coef, rhs) in rows:
            lhs = sum(c * sol.solution.get(v, Fraction(0)) for v, c in coef.items())
            checks.append({"lhs": format_rational(lhs), "rhs": format_rational(rhs),
                           "ok": lhs == rhs})
        out["solution"] = {v: format_rational(s) for v, s in sol.solution.items()}
        out["verification"] = {"ok": all(c["ok"] for c in checks), "checks": checks}
    else:
        out["solution"] = sol.display_solution()
        out["params"] = sol.params
        out["verification"] = {"ok": True, "reason": "solución infinita (parametrizada)"}
    return out


def _linear_form(text: str, variables: set):
    """Forma lineal: devuelve (coeficientes por variable, término constante)."""
    node = X.parse(text)
    coef: dict[str, Fraction] = {}
    const = Fraction(0)
    for t in _flatten_sum(node):
        c, v = _linear_term(t, variables)
        if v is None:
            const += c
        else:
            coef[v] = coef.get(v, Fraction(0)) + c
    return coef, const


def _flatten_sum(node):
    if node[0] == "bin" and node[1] in ("+", "-"):
        left = _flatten_sum(node[2])
        right = node[3]
        if node[1] == "-":
            right = ("neg", right)
        return left + _flatten_sum(right)
    if node[0] == "neg":
        return [("neg", node[1])]
    return [node]


def _linear_term(node, variables: set):
    sign = Fraction(1)
    cur = node
    while cur[0] == "neg":
        sign = -sign
        cur = cur[1]
    if cur[0] == "num":
        return sign * cur[1], None
    if cur[0] == "var":
        variables.add(cur[1])
        return sign, cur[1]
    if cur[0] == "bin" and cur[1] == "*":
        c1, v1 = _linear_term(cur[2], variables)
        c2, v2 = _linear_term(cur[3], variables)
        if v1 is not None and v2 is not None:
            raise X.ExprSyntaxError("producto de variables (no lineal)")
        return sign * c1 * c2, v1 if v2 is None else v2
    if cur[0] == "bin" and cur[1] == "^":
        if cur[2][0] == "var" and cur[3][0] == "num" and cur[3][1] == 1:
            variables.add(cur[2][1])
            return sign, cur[2][1]
        raise X.ExprSyntaxError("solo se permiten términos lineales")
    if cur[0] == "bin" and cur[1] == "/":
        # coeficiente fraccional: 1/2·y, (3/4)x, x/2 …
        c1, v1 = _linear_term(cur[2], variables)
        c2, v2 = _linear_term(cur[3], variables)
        if v2 is not None:
            raise X.ExprSyntaxError("variable en denominador (no lineal)")
        if c2 == 0:
            raise X.ExprSyntaxError("división por cero en el sistema")
        return sign * c1 / c2, v1
    if cur[0] == "call":
        raise X.ExprSyntaxError("funciones no permitidas en sistemas lineales")
    raise X.ExprSyntaxError(f"término no lineal en el sistema")
