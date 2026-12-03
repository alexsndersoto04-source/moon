"""Capa probabilística del MOTOR: estimación, aprendizaje y decisión.

- Beta-Binomial: posterior de tasas de éxito (aprendizaje real desde la
  base de conocimiento: cada intento actualiza los priors).
- Thompson Sampling + UCB1: asignación de esfuerzo entre solves/patrones.
- Wilson: intervalos de confianza para proporciones.
- Monte Carlo con intervalos: estimación cuando el cómputo exacto es caro.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass


# ---------------------------------------------------------------------- #
#  Beta-Binomial
# ---------------------------------------------------------------------- #

@dataclass
class BetaPosteriors:
    """Posterior Beta(α, β) sobre una tasa de éxito."""
    alpha: float = 1.0
    beta: float = 1.0

    @classmethod
    def uniform(cls):
        return cls()

    def update(self, successes: int, trials: int = 1):
        self.alpha += successes
        self.beta += max(0, trials - successes)
        return self

    @property
    def mean(self) -> float:
        return self.alpha / (self.alpha + self.beta)

    @property
    def variance(self) -> float:
        a, b = self.alpha, self.beta
        return (a * b) / ((a + b) ** 2 * (a + b + 1))

    def sample(self, rng: random.Random | None = None) -> float:
        r = rng or random
        return r.betavariate(self.alpha, self.beta)

    def credible_interval(self, q: float = 0.025) -> tuple[float, float]:
        """(lo, hi) del intervalo creíble central 1−2q (q = cola por lado).
        q=0.025 → IC 95%; cuantiles vía muestreo (suficiente para rankings)."""
        r = random.Random(12345)
        xs = sorted(self.sample(r) for _ in range(2000))
        n = len(xs)
        lo = xs[min(int(q * n), n - 1)]
        hi = xs[max(int((1 - q) * n) - 1, 0)]
        return lo, hi


def wilson(successes: int, trials: int, z: float = 1.96) -> tuple[float, float, float]:
    """Intervalo de Wilson + estimación puntual. (p̂, lo, hi)."""
    if trials <= 0:
        return (0.0, 0.0, 1.0)
    p = successes / trials
    denom = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / denom
    spread = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denom
    return (p, max(0.0, center - spread), min(1.0, center + spread))


def bayes_factor(obs_successes: int, obs_trials: int,
                 prior_alpha: float = 1.0, prior_beta: float = 1.0) -> float:
    """Ratio de verosimilitud Bayesiano actualizado (aprox. secuencial)."""
    post = BetaPosteriors(prior_alpha, prior_beta).update(obs_successes, obs_trials)
    prior_mean = prior_alpha / (prior_alpha + prior_beta)
    if prior_mean <= 0 or prior_mean >= 1:
        return float("inf") if post.mean > prior_mean else 0.0
    return post.mean / prior_mean


# ---------------------------------------------------------------------- #
#  Bandits para asignación de esfuerzo
# ---------------------------------------------------------------------- #

@dataclass
class Arm:
    name: str
    attempts: int = 0
    successes: int = 0

    def record(self, success: bool):
        self.attempts += 1
        if success:
            self.successes += 1

    @property
    def rate(self) -> float:
        return self.successes / self.attempts if self.attempts else 0.0

    def thompson(self, rng: random.Random | None = None) -> float:
        return BetaPosteriors(1.0 + self.successes, 1.0 + self.attempts - self.successes).sample(rng)

    def ucb1(self, total: int, exploration: float = 2.0) -> float:
        if self.attempts == 0:
            return float("inf")
        return self.rate + exploration * math.sqrt(math.log(max(total, 2)) / self.attempts)


class BanditPool:
    """Colección de brazos con estrategias de selección."""

    def __init__(self):
        self.arms: dict[str, Arm] = {}

    def add(self, name: str):
        self.arms.setdefault(name, Arm(name))

    def sync(self, name: str, attempts: int, successes: int):
        arm = self.arms.setdefault(name, Arm(name))
        arm.attempts, arm.successes = attempts, successes

    def record(self, name: str, success: bool):
        self.arms.setdefault(name, Arm(name)).record(success)

    def select(self, strategy: str = "thompson", rng: random.Random | None = None,
               exclude: set | None = None) -> str:
        """Elige un brazo. 'thompson' explora/explota bayesiano; 'ucb1' optimista."""
        rng = rng or random.Random()
        exclude = exclude or set()
        candidates = [a for n, a in self.arms.items() if n not in exclude]
        if not candidates:
            candidates = list(self.arms.values())
        if not candidates:
            raise ValueError("pool de brazos vacío")
        if strategy == "ucb1":
            total = sum(a.attempts for a in candidates)
            best = max(candidates, key=lambda a: a.ucb1(total))
            return best.name
        return max(candidates, key=lambda a: a.thompson(rng)).name

    def ranked(self) -> list[dict]:
        total = sum(a.attempts for a in self.arms.values())
        rows = []
        for a in self.arms.values():
            p, lo, hi = wilson(a.successes, a.attempts)
            rows.append({"name": a.name, "attempts": a.attempts, "successes": a.successes,
                         "rate": round(p, 4), "ci": (round(lo, 4), round(hi, 4)),
                         "thompson": round(a.thompson(), 4),
                         "ucb1": round(a.ucb1(total), 4) if a.attempts else None})
        rows.sort(key=lambda r: -r["rate"])
        return rows


# ---------------------------------------------------------------------- #
#  Monte Carlo
# ---------------------------------------------------------------------- #

def monte_carlo(trial_fn, n: int = 20000, rng: random.Random | None = None):
    """Estima P(éxito) de trial_fn() (o trial_fn(rng)) -> bool, con IC de Wilson.

    Devuelve (p_hat, lo, hi, n_efectivo). La precisión crece con √n.
    """
    import inspect
    try:
        params = list(inspect.signature(trial_fn).parameters.values())
        takes_arg = any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
                        for p in params)
    except (TypeError, ValueError):
        takes_arg = True
    rng = rng or random.Random()
    hits = 0
    done = 0
    for _ in range(n):
        try:
            ok = trial_fn(rng) if takes_arg else trial_fn()
        except TypeError:
            ok = trial_fn(rng)
        if bool(ok):
            hits += 1
        done += 1
    p, lo, hi = wilson(hits, done)
    return p, lo, hi, done


def expected_value(payoffs: list[float], probs: list[float] | None = None) -> float:
    """Valor esperado; si no hay probs, uniforme."""
    if not payoffs:
        return 0.0
    if probs is None:
        return sum(payoffs) / len(payoffs)
    s = sum(probs)
    return sum(p * w for p, w in zip(probs, payoffs)) / s if s else 0.0


def entropy(counts: list[float]) -> float:
    """Entropía de Shannon (bits) de una distribución."""
    total = sum(counts)
    if total <= 0:
        return 0.0
    h = 0.0
    for c in counts:
        if c > 0:
            p = c / total
            h -= p * math.log2(p)
    return h
