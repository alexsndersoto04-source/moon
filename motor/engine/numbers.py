"""Teoría de números y combinatoria exacta del MOTOR.

Todo con enteros Python (arbitrarios): Miller-Rabin determinista,
factorización por división tentativa + Pollard-Brent, CRT, logaritmo
discreto BSGS, φ, σ, d(n), combinatoria y particiones.
"""

from __future__ import annotations

import math
import random
from fractions import Fraction

# Testigos deterministas: válidos para n < 3.317e24 (y más allá en la práctica)
_MR_WITNESSES_SMALL = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]


def isqrt(n: int) -> int:
    if n < 0:
        raise ValueError("isqrt de negativo")
    if n == 0:
        return 0
    x = math.isqrt(n)
    return x


def is_square(n: int) -> bool:
    return n >= 0 and isqrt(n) ** 2 == n


def iroot(n: int, e: int) -> int:
    """Raíz e-ésima entera por búsqueda binaria (exacta, sin flotantes)."""
    if n < 0:
        raise ValueError("iroot de negativo")
    if n < 2 or e == 1:
        return n
    lo, hi = 1, 1 << (n.bit_length() // e + 1)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if mid**e <= n:
            lo = mid
        else:
            hi = mid - 1
    return lo


def perfect_power(n: int):
    """Devuelve (base mínima, exponente) si n = b^e con e>=2; si no None."""
    if n < 4:
        return None
    for e in range(n.bit_length(), 1, -1):
        b = iroot(n, e)
        if b >= 2 and b**e == n:
            return (b, e)
    return None


def is_probable_prime(n: int) -> bool:
    """Miller-Rabin. Determinista para n < 3.3e24; probabilístico después."""
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47):
        if n == p:
            return True
        if n % p == 0:
            return False
    d = n - 1
    s = 0
    while d % 2 == 0:
        d //= 2
        s += 1
    witnesses = _MR_WITNESSES_SMALL if n < 3_317_044_064_679_887_385_961_981 else None
    for a in (witnesses or random.sample(range(2, n - 1), 64)):
        a %= n
        if a == 0:
            continue
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def _pollard_brent(n: int) -> int | None:
    if n % 2 == 0:
        return 2
    while True:
        x = random.randrange(2, n)
        y = x
        c = random.randrange(1, n)
        d = 1
        while d == 1:
            x = (x * x + c) % n
            y = (y * y + c) % n
            y = (y * y + c) % n
            d = math.gcd(abs(x - y), n)
        if d != n:
            return d


def factorize(n: int) -> dict[int, int]:
    """Factorización primaria completa {primo: exponente}."""
    if n <= 1:
        return {}
    n = abs(n)
    factors: dict[int, int] = {}
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47):
        while n % p == 0:
            factors[p] = factors.get(p, 0) + 1
            n //= p
    stack = [n] if n > 1 else []
    while stack:
        m = stack.pop()
        if m == 1:
            continue
        if is_probable_prime(m):
            factors[m] = factors.get(m, 0) + 1
            continue
        # división tentativa acotada antes de Pollard
        found = False
        limit = min(100000, int(m**0.5) + 1)
        d = 49
        for p in range(53, limit, 2):
            if m % p == 0:
                factors[p] = factors.get(p, 0) + 1
                while m % p == 0:
                    m //= p
                if m > 1:
                    stack.append(m)
                found = True
                break
        if found:
            continue
        d = _pollard_brent(m)
        stack.append(d)
        stack.append(m // d)
    return dict(sorted(factors.items()))


def divisors(n: int) -> list[int]:
    if n == 0:
        return []
    n = abs(n)
    fs = factorize(n)
    divs = [1]
    for p, e in fs.items():
        divs = [d * p**k for d in divs for k in range(e + 1)]
    return sorted(divs)


def sigma(n: int, k: int = 1) -> int:
    """Suma de divisores elevados a k."""
    return sum(d**k for d in divisors(n))


def euler_phi(n: int) -> int:
    if n <= 0:
        return 0
    r = n
    for p in factorize(n):
        r = r // p * (p - 1)
    return r


def num_divisors(n: int) -> int:
    if n <= 0:
        return 0
    return math.prod(e + 1 for e in factorize(n).values())


def egcd(a: int, b: int) -> tuple[int, int, int]:
    old_r, r = a, b
    old_s, s = 1, 0
    old_t, t = 0, 1
    while r:
        q = old_r // r
        old_r, r = r, old_r - q * r
        old_s, s = s, old_s - q * s
        old_t, t = t, old_t - q * t
    return old_r, old_s, old_t


def modinv(a: int, m: int) -> int:
    g, x, _ = egcd(a % m, m)
    if g != 1:
        raise ValueError(f"{a} no es invertible módulo {m}")
    return x % m


def modpow(a: int, b: int, m: int) -> int:
    return pow(a % m, b, m) if m > 1 else 0


def crt(congruences: list[tuple[int, int]]) -> tuple[int, int] | None:
    """CRT general (módulos no necesariamente coprimos).
    Devuelve (x, M) o None si incompatible. x en [0, M)."""
    x, m = congruences[0]
    x, m = x % m, m
    for a, mod in congruences[1:]:
        a, mod = a % mod, mod
        g, p, q = egcd(m, mod)
        diff = (a - x) % mod
        if diff % g != 0:
            return None
        lcm = m // g * mod
        x = (x + p * (diff // g) * m) % lcm
        m = lcm
    return x, m


def discrete_log(a: int, b: int, m: int) -> int | None:
    """BSGS: menor x >= 0 con a^x ≡ b (mod m). None si no existe.
    Con gcd(a,m) != 1 el BSGS estándar no aplica: respaldo por búsqueda."""
    if m <= 0:
        return None
    if m == 1:
        return 0
    a, b = a % m, b % m
    if b == 1:
        return 0                # a^0 = 1 siempre es la solución mínima
    if math.gcd(a, m) != 1:
        # a no invertible: búsqueda directa (correcta, O(m))
        cur = 1 % m
        for x in range(m):
            if cur == b:
                return x
            cur = cur * a % m
        return None
    n = math.isqrt(m) + 1
    table = {}
    cur = b
    for j in range(n):
        table[cur] = j          # sobreescribe: conserva el MAYOR j (x mínimo)
        cur = cur * a % m
    an = pow(a, n, m)
    cur = 1
    for i in range(n + 1):
        if cur in table:
            x = i * n - table[cur]
            if x >= 0 and pow(a, x, m) == b:
                return x
        cur = cur * an % m
    return None


def next_prime(n: int) -> int:
    k = max(2, n + 1)
    while not is_probable_prime(k):
        k += 1
    return k


def digit_sum(n: int) -> int:
    return sum(int(c) for c in str(abs(n)))


def digital_root(n: int) -> int:
    n = abs(n)
    return n if n < 10 else 1 + (n - 1) % 9


def rev_digits(n: int) -> int:
    s = str(abs(n))
    r = int(s[::-1])
    return -r if n < 0 else r


def is_happy(n: int) -> bool:
    seen = set()
    while n != 1 and n not in seen:
        seen.add(n)
        n = sum(int(c) ** 2 for c in str(abs(n)))
    return n == 1


# ---------------------------------------------------------------------- #
#  Combinatoria
# ---------------------------------------------------------------------- #

def binomial(n: int, k: int) -> int:
    if k < 0 or n < 0:
        return 0
    return math.comb(n, k)


def multinomial(*counts: int) -> int:
    total = sum(counts)
    r = math.factorial(total)
    for c in counts:
        r //= math.factorial(c)
    return r


def permutations_with_repetition(n: int, k: int) -> int:
    return n**k if n > 0 else (1 if k == 0 else 0)


def catalan(n: int) -> int:
    if n < 0:
        return 0
    return math.comb(2 * n, n) // (n + 1)


def stirling_second(n: int, k: int) -> int:
    if n == 0 and k == 0:
        return 1
    if n == 0 or k == 0 or k > n:
        return 0
    row = [0] * (k + 1)
    row[0] = 1
    for i in range(1, n + 1):
        for j in range(min(i, k), 0, -1):
            row[j] = j * row[j] + row[j - 1]
        row[0] = 0
    return row[k]


def bell(n: int) -> int:
    """Números de Bell (triángulo de Akiyama-Teichmann), n <= ~500.
    B(n) = primer elemento de la fila n; fila i: [último de fila i-1,
    y para j≥1: fila_i[j] = fila_i[j-1] + fila_{i-1}[j-1]]."""
    if n == 0:
        return 1
    row = [1]
    for i in range(1, n + 1):
        nxt = [0] * (i + 1)
        nxt[0] = row[-1]
        for j in range(1, i + 1):
            nxt[j] = nxt[j - 1] + row[j - 1]
        row = nxt
    return row[0]


def partitions(n: int) -> int:
    """p(n): número de particiones (DP), n <= 5000 razonable."""
    if n < 0:
        return 0
    dp = [0] * (n + 1)
    dp[0] = 1
    for k in range(1, n + 1):
        for t in range(k, n + 1):
            dp[t] += dp[t - k]
    return dp[n]


def fib(n: int) -> int:
    """Fibonacci exacto con identidades de doble índice (rápido)."""
    if n < 0:
        raise ValueError("n negativo")
    if n < 2:
        return n

    def _fib(k):
        if k == 0:
            return (0, 1)
        a, b = _fib(k >> 1)
        c = a * (2 * b - a)
        d = a * a + b * b
        if k & 1:
            return (d, c + d)
        return (c, d)

    return _fib(n)[0]


def lucas(n: int) -> int:
    if n < 0:
        raise ValueError("n negativo")
    a, b = 2, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def pell(n: int) -> int:
    a, b = 0, 1
    for _ in range(n):
        a, b = b, 2 * b + a
    return a


def tribonacci(n: int) -> int:
    seq = [0, 0, 1]
    if n < 3:
        return seq[n]
    for _ in range(3, n + 1):
        seq.append(seq[-1] + seq[-2] + seq[-3])
        seq.pop(0)
    return seq[-1]


def triangular(n: int) -> int:
    return n * (n + 1) // 2


def format_frac(v) -> str:
    """Formato humano de Fraction/int/float."""
    if isinstance(v, Fraction):
        return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"
    if isinstance(v, float):
        if v == int(v) and abs(v) < 1e15:
            return str(int(v))
        return f"{v:.10g}"
    return str(v)
