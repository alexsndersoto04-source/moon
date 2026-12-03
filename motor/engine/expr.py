"""Lenguaje matemático del MOTOR: tokenizado, parser, evaluador exacto
y normalización a polinomios. Sin `eval`: todo se parsea a AST y se
evalúa con aritmética exacta (Fraction) cuando es posible.

Gramática
    expr   := term (('+'|'-') term)*
    term   := unary (('*'|'/'|'%') unary)*
    unary  := ('+'|'-') unary | postfix
    postfix:= primary ('!')*
    primary:= NUMBER | CONST | NAME '(' expr (',' expr)* ')' | NAME | '(' expr ')'
"""

from __future__ import annotations

import math
import re
from decimal import Decimal, getcontext
from fractions import Fraction

getcontext().prec = 50

FUNCTIONS = {
    "sqrt", "abs", "ln", "log", "log10", "log2", "exp", "sin", "cos", "tan",
    "asin", "acos", "atan", "sinh", "cosh", "tanh", "min", "max", "gcd",
    "lcm", "floor", "ceil", "round", "fact", "sign",
}
CONSTS = {"pi": math.pi, "e": math.e, "π": math.pi}

_TOKEN_RE = re.compile(
    r"""
    \s+
  | (?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<name>[A-Za-zπ_][A-Za-z0-9π_]*)
  | (?P<op>\*\*|[-+*/^%!(),=<>])
    """,
    re.VERBOSE,
)


class ExprError(ValueError):
    pass


class Token:
    __slots__ = ("kind", "value", "pos")

    def __init__(self, kind: str, value, pos: int):
        self.kind, self.value, self.pos = kind, value, pos

    def __repr__(self):  # pragma: no cover
        return f"Token({self.kind},{self.value!r})"


_SUP = {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
        "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9"}
_SUP_RUN = re.compile("[" + "".join(_SUP) + "]+")


def _normalize_unicode(text: str) -> str:
    """Acepta entrada humana: x², x¹², √9, 3×4, 10÷2, 2·x, −5."""
    text = text.replace("−", "-").replace("–", "-").replace("—", "-")
    text = text.replace("×", "*").replace("·", "*").replace("÷", "/")
    # runs de superíndices → ^nn (x¹² → x^12)
    text = _SUP_RUN.sub(lambda m: "^" + "".join(_SUP[c] for c in m.group()), text)
    # √(expr) anidado y √N
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"√\s*\(([^()]*)\)", r"sqrt(\1)", text)
    text = re.sub(r"√\s*(\d+(?:\.\d+)?(?:/\d+)?)", r"sqrt(\1)", text)
    return text


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    pos = 0
    text = _normalize_unicode(text)
    n = len(text)
    while pos < n:
        m = _TOKEN_RE.match(text, pos)
        if not m:
            raise ExprError(f"Símbolo no reconocido en posición {pos}: {text[pos]!r}")
        pos = m.end()
        if m.lastgroup is None and m.group().isspace():
            continue
        if m.group("num") is not None:
            raw = m.group("num")
            if re.fullmatch(r"\d+", raw):
                tokens.append(Token("num", Fraction(int(raw)), m.start()))
            else:
                tokens.append(Token("num", Fraction(Decimal(raw)), m.start()))
        elif m.group("name") is not None:
            tokens.append(Token("name", m.group("name"), m.start()))
        else:
            tokens.append(Token("op", m.group("op"), m.start()))
    return tokens


# ---------------------------------------------------------------------- #
#  AST: ('num', Fraction) ('var', str) ('bin', op, l, r) ('neg', x)
#       ('call', name, [args]) ('fact', x)
# ---------------------------------------------------------------------- #

def _peek(tokens, i):
    return tokens[i] if i < len(tokens) else None


class Parser:
    def __init__(self, tokens: list[Token]):
        self.t = tokens
        self.i = 0

    def error(self, msg):
        tok = _peek(self.t, self.i)
        where = f" (cerca de {tok.value!r})" if tok else " (fin de entrada)"
        raise ExprError(msg + where)

    def parse(self):
        node = self.expr()
        if self.i != len(self.t):
            self.error("Expresión inesperada al final")
        return node

    def expr(self):
        node = self.term()
        while True:
            tok = _peek(self.t, self.i)
            if tok and tok.kind == "op" and tok.value in ("+", "-"):
                self.i += 1
                node = ("bin", tok.value, node, self.term())
            else:
                return node

    def term(self):
        node = self.unary()
        while True:
            tok = _peek(self.t, self.i)
            if tok and tok.kind == "op" and tok.value in ("*", "/", "%"):
                self.i += 1
                node = ("bin", tok.value, node, self.unary())
            elif tok is not None and (
                tok.kind in ("num", "name")
                or (tok.kind == "op" and tok.value == "(")
            ):
                # multiplicación implícita: 2x, 3(x+1), (x+1)(x-1)
                node = ("bin", "*", node, self.unary())
            else:
                return node

    def unary(self):
        tok = _peek(self.t, self.i)
        if tok and tok.kind == "op" and tok.value in ("+", "-"):
            self.i += 1
            inner = self.unary()
            return ("neg", inner) if tok.value == "-" else inner
        return self.power()

    def power(self):
        node = self.postfix()
        tok = _peek(self.t, self.i)
        if tok and tok.kind == "op" and tok.value in ("^", "**"):
            self.i += 1
            return ("bin", "^", node, self.unary())
        return node

    def postfix(self):
        node = self.primary()
        while True:
            tok = _peek(self.t, self.i)
            if tok and tok.kind == "op" and tok.value == "!":
                self.i += 1
                node = ("fact", node)
            else:
                return node

    def primary(self):
        tok = _peek(self.t, self.i)
        if tok is None:
            self.error("Entrada incompleta")
        if tok.kind == "num":
            self.i += 1
            return ("num", tok.value)
        if tok.kind == "name":
            self.i += 1
            name = tok.value.lower()
            nxt = _peek(self.t, self.i)
            if nxt and nxt.kind == "op" and nxt.value == "(" and name in FUNCTIONS:
                self.i += 1
                args = []
                if not (nxt2 := _peek(self.t, self.i)) or nxt2.value != ")":
                    args.append(self.expr())
                    while _peek(self.t, self.i) and _peek(self.t, self.i).value == ",":
                        self.i += 1
                        args.append(self.expr())
                close = _peek(self.t, self.i)
                if not close or close.value != ")":
                    self.error("Falta ')'")
                self.i += 1
                return ("call", name, args)
            # nombre seguido de '(' sin ser función → multiplicación implícita
            # (x(x-1) = x*(x-1)); el término lo une con mayor claridad
            if name in CONSTS:
                return ("num", CONSTS[name])
            if name in FUNCTIONS:
                raise ExprError(f"`{name}` es función: usa {name}(x)")
            return ("var", name)
        if tok.kind == "op" and tok.value == "(":
            self.i += 1
            node = self.expr()
            close = _peek(self.t, self.i)
            if not close or close.value != ")":
                self.error("Falta ')'")
            self.i += 1
            return node
        self.error("Token inesperado")

    def parse_all(self):
        nodes = []
        while self.i < len(self.t):
            nodes.append(self.expr())
            tok = _peek(self.t, self.i)
            if tok and tok.kind == "op" and tok.value == ",":
                self.i += 1
            else:
                break
        return nodes


def parse(text: str):
    return Parser(tokenize(text)).parse()


# ---------------------------------------------------------------------- #
#  Evaluación exacta
# ---------------------------------------------------------------------- #

def _is_int_fraction(v) -> bool:
    return isinstance(v, int) or (isinstance(v, Fraction) and v.denominator == 1)


def _exact_sqrt(v):
    """sqrt exacta si el radicando es racional de cuadrado perfecto; si no, float."""
    if v < 0:
        raise ExprError("sqrt de negativo (fuera de los reales)")
    if isinstance(v, Fraction):
        num, den = v.numerator, v.denominator
        rn, rd = math.isqrt(num), math.isqrt(den)
        if rn * rn == num and rd * rd == den:
            return Fraction(rn, rd)
        s = math.sqrt(float(v))
        # intento de forma exacta a*sqrt(b)
        f = Fraction(v).limit_denominator(10**9)
        n2, d2 = f.numerator * f.denominator, f.denominator * f.denominator
        k = math.isqrt(n2)
        if k * k * d2 == f.numerator * f.denominator * f.denominator and k * k == n2 * d2:
            return Fraction(k, f.denominator)
        return s
    return math.sqrt(v)


def _factorial_int(v):
    f = v
    if isinstance(f, Fraction):
        if f.denominator != 1 or f < 0:
            raise ExprError("factorial solo para enteros >= 0")
        f = f.numerator
    if not isinstance(f, int) or f < 0:
        raise ExprError("factorial solo para enteros >= 0")
    if f > 5000:
        raise ExprError("factorial demasiado grande")
    return math.factorial(f)


def eval_node(node, env: dict | None = None):
    """Evalúa el AST. Devuelve Fraction/int (exacto) o float (transcendente)."""
    env = env or {}
    kind = node[0]
    if kind == "num":
        return node[1]
    if kind == "var":
        name = node[1]
        if name not in env:
            raise ExprError(f"Variable sin valor: {name}")
        return env[name]
    if kind == "neg":
        return -eval_node(node[1], env)
    if kind == "fact":
        return _factorial_int(eval_node(node[1], env))
    if kind == "bin":
        op = node[1]
        a = eval_node(node[2], env)
        b = eval_node(node[3], env)
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            if b == 0:
                raise ExprError("División por cero")
            if isinstance(a, (Fraction, int)) and isinstance(b, (Fraction, int)):
                return Fraction(a) / Fraction(b)
            return a / b
        if op == "%":
            if isinstance(a, (Fraction, int)) and isinstance(b, (Fraction, int)):
                if b == 0:
                    raise ExprError("Módulo por cero")
                return Fraction(a) % Fraction(b) if isinstance(a, Fraction) or isinstance(b, Fraction) else a % b
            return math.fmod(a, b)
        if op == "^":
            if isinstance(b, Fraction) and b.denominator == 1:
                e = int(b)
                if isinstance(a, (Fraction, int)) and e >= 0:
                    return Fraction(a) ** e
                if isinstance(a, (Fraction, int)) and e < 0 and a != 0:
                    return Fraction(a) ** e  # Fraction acepta exponente negativo
                return float(a) ** e
            if isinstance(a, (Fraction, int)) and a > 0:
                return float(a) ** float(b)
            raise ExprError("Potencia no real con base negativa")
        raise ExprError(f"Operador desconocido: {op}")
    if kind == "call":
        name = node[1]
        args = [eval_node(a, env) for a in node[2]]
        return _call(name, args)
    raise ExprError(f"Nodo desconocido: {kind}")


def _call(name: str, args: list):
    def need(k=1):
        if len(args) < k:
            raise ExprError(f"{name}() espera {k} argumento(s)")

    if name == "sqrt":
        need()
        return _exact_sqrt(args[0])
    if name == "abs":
        need()
        return abs(args[0])
    if name == "floor" or name == "ceil":
        need()
        v = math.floor(args[0]) if name == "floor" else math.ceil(args[0])
        return Fraction(v)
    if name == "round":
        need()
        return Fraction(round(float(args[0])))
    if name == "sign":
        need()
        return Fraction((args[0] > 0) - (args[0] < 0))
    if name in ("gcd", "lcm"):
        need(2)
        ints = []
        for a in args[:2]:
            if not _is_int_fraction(a):
                raise ExprError(f"{name}() requiere enteros")
            ints.append(int(a))
        r = math.gcd(*ints) if name == "gcd" else math.lcm(*ints)
        return Fraction(r)
    if name == "fact":
        need()
        return Fraction(_factorial_int(args[0]))
    if name == "min" or name == "max":
        if not args:
            raise ExprError(f"{name}() requiere argumentos")
        return min(args) if name == "min" else max(args)
    # trig / exp / log -> float
    need()
    fn = {
        "ln": math.log, "log": math.log10, "log10": math.log10, "log2": math.log2,
        "exp": math.exp, "sin": math.sin, "cos": math.cos, "tan": math.tan,
        "asin": math.asin, "acos": math.acos, "atan": math.atan,
        "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
    }[name]
    if name in ("ln", "log", "log10", "log2") and float(args[0]) <= 0:
        raise ExprError(f"{name}() de valor no positivo")
    return fn(float(args[0]))


def evaluate(text: str, env: dict | None = None):
    """Evalúa una expresión completa de forma exacta cuando se pueda."""
    return eval_node(parse(text), env)


# ---------------------------------------------------------------------- #
#  Normalización a polinomio univariado
# ---------------------------------------------------------------------- #
# Polinomio = lista de Fraction; índice = exponente. den: lista (id.)

class ExprSyntaxError(ExprError):
    pass


def poly_add(a, b):
    out = list(a)
    for i, c in enumerate(b):
        if i < len(out):
            out[i] += c
        else:
            out.append(c)
    return _trim(out)


def poly_sub(a, b):
    out = list(a)
    for i, c in enumerate(b):
        if i < len(out):
            out[i] -= c
        else:
            out.append(-c)
    return _trim(out)


def poly_mul(a, b):
    out = [Fraction(0)] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                if y:
                    out[i + j] += x * y
    return _trim(out)


def poly_scale(a, c: Fraction):
    return _trim([x * c for x in a])


def poly_trim(p):
    return _trim(p)


def _trim(p):
    p = list(p)
    while p and p[-1] == 0:
        p.pop()
    return p or [Fraction(0)]


def poly_degree(p):
    t = _trim(p)
    return -1 if t == [Fraction(0)] else len(t) - 1


def poly_eval(p, x):
    r = Fraction(0)
    for c in reversed(p):
        r = r * x + c
    return r


def poly_derivative(p):
    if poly_degree(p) <= 0:
        return [Fraction(0)]
    return _trim([Fraction(i) * p[i] for i in range(1, len(p))])


def poly_divmod(a, b):
    """División exacta o con residuo de polinomios (coeficientes racionales)."""
    a, b = _trim(a), _trim(b)
    if b == [Fraction(0)]:
        raise ExprError("división polinómica por cero")
    q = [Fraction(0)] * (max(len(a) - len(b) + 1, 1))
    r = list(a)
    db = poly_degree(b)
    while True:
        r = _trim(r)
        dr = poly_degree(r)
        if dr < db:
            break
        coef = r[dr] / b[db]
        shift = dr - db
        while len(q) <= shift:
            q.append(Fraction(0))
        q[shift] += coef
        for i in range(db + 1):
            r[shift + i] -= coef * b[i]
    return _trim(q), _trim(r)


def poly_gcd(a, b):
    a, b = _trim(a), _trim(b)
    # normalizar mónicos
    while not (a == [Fraction(0)] and b == [Fraction(0)]):
        if poly_degree(b) < 0:
            a, b = b, a
            continue
        _, r = poly_divmod(a, b)
        a, b = b, r
    return _trim(a)


def to_poly(node, var: str):
    """Convierte AST -> (numerador, denominador) como polinomios en `var`.

    Lanza ExprSyntaxError si la expresión no es racional (funciones,
    otras variables, exponentes no enteros).
    """
    num, den = _to_poly_node(node, var)
    return _trim(num), _trim(den)


def _to_poly_node(node, var):
    kind = node[0]
    zero = [Fraction(0)]
    one = [Fraction(1)]
    if kind == "num":
        v = node[1]
        if isinstance(v, float):
            f = Fraction(v)
            if f.denominator > 10**6:
                raise ExprSyntaxError("Constante irrational no permitida en polinomio")
            return [f], one
        return [Fraction(v)], one
    if kind == "var":
        if node[1] != var:
            raise ExprSyntaxError(f"Variable no soportada en polinomio: {node[1]}")
        return [Fraction(0), Fraction(1)], one
    if kind == "neg":
        n, d = _to_poly_node(node[1], var)
        return poly_scale(n, Fraction(-1)), d
    if kind == "fact":
        raise ExprSyntaxError("factorial no soportado en polinomios")
    if kind == "call":
        raise ExprSyntaxError(f"funciones no soportadas en polinomios: {node[1]}")
    if kind == "bin":
        op = node[1]
        ln, ld = _to_poly_node(node[2], var)
        rn, rd = _to_poly_node(node[3], var)
        if op == "+":
            return poly_add(poly_mul(ln, rd), poly_mul(rn, ld)), poly_mul(ld, rd)
        if op == "-":
            return poly_sub(poly_mul(ln, rd), poly_mul(rn, ld)), poly_mul(ld, rd)
        if op == "*":
            return poly_mul(ln, rn), poly_mul(ld, rd)
        if op in ("/", "%"):
            if op == "%":
                raise ExprSyntaxError("módulo no soportado en polinomios")
            return poly_mul(ln, rd), poly_mul(ld, rn)
        if op in ("^", "**"):
            # el exponente debe ser una constante exacta
            if len(rn) > 1:
                raise ExprSyntaxError("exponente no constante")
            e = rn[0] if rn else Fraction(0)
            if not isinstance(e, Fraction) or e.denominator != 1:
                raise ExprSyntaxError("exponente no entero")
            e = int(e)
            if e < 0:
                return poly_pow(ld, -e), poly_pow(ln, -e)
            if e == 0:
                return one, [Fraction(1)]
            return poly_pow(ln, e), poly_pow(ld, e)
        raise ExprSyntaxError(f"operador no soportado: {op}")
    raise ExprSyntaxError(f"nodo no soportado: {kind}")


def poly_pow(p, e: int):
    if e < 0:
        raise ExprError("poly_pow con exponente negativo")
    result = [Fraction(1)]
    base = _trim(p)
    while e:
        if e & 1:
            result = poly_mul(result, base)
        base = poly_mul(base, base)
        e >>= 1
    return result


def poly_to_str(p) -> str:
    """Forma legible de un polinomio en x."""
    p = _trim(p)
    if p == [Fraction(0)]:
        return "0"
    parts = []
    for i in range(len(p) - 1, -1, -1):
        c = p[i]
        if c == 0:
            continue
        sign = "-" if c < 0 else "+"
        mag = abs(c)
        if i == 0:
            body = str(mag)
        else:
            xs = "x" if i == 1 else f"x^{i}"
            body = xs if mag == 1 else f"{mag}{xs}"
        parts.append((sign, body))
    out = []
    for idx, (sign, body) in enumerate(parts):
        if idx == 0:
            out.append(("-" if sign == "-" else "") + body)
        else:
            out.append(f" {sign} {body}")
    return "".join(out)


# ---------------------------------------------------------------------- #
#  Utilidades de ecuaciones
# ---------------------------------------------------------------------- #

def split_equation(text: str) -> tuple[str, str]:
    if text.count("=") != 1:
        raise ExprSyntaxError("Se espera exactamente un '=' en la ecuación")
    lhs, rhs = text.split("=")
    return lhs.strip(), rhs.strip()


def parse_equation_poly(text: str, var: str = "x"):
    """Devuelve (polinomios normalizados de lhs-rhs=0, numerador, denominador)."""
    lhs_s, rhs_s = split_equation(text)
    ln, ld = to_poly(parse(lhs_s), var)
    rn, rd = to_poly(parse(rhs_s), var)
    num = poly_sub(poly_mul(ln, rd), poly_mul(rn, ld))
    den = poly_mul(ld, rd)
    return num, den
