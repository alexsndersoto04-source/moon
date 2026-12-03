"""Tests de la capa probabilística."""
import random
import unittest

from engine import probability as PR


class TestBayesiano(unittest.TestCase):
    def test_beta_concentra(self):
        rng = random.Random(1)
        b = PR.BetaPosteriors(1.0, 1.0)
        for _ in range(200):
            b.update(rng.random() < 0.8)
        self.assertGreater(b.mean, 0.7)
        self.assertLess(b.variance, 0.002)

    def test_intervalo_ordenado(self):
        b = PR.BetaPosteriors(3.0, 7.0)
        lo, hi = b.credible_interval(0.025)
        self.assertLess(lo, hi)
        self.assertGreater(lo, 0.0)
        self.assertLess(hi, 1.0)

    def test_wilson(self):
        p, lo, hi = PR.wilson(8, 10)
        self.assertAlmostEqual(p, 0.8)
        self.assertLess(lo, p)
        self.assertLess(p, hi)
        p0, lo0, hi0 = PR.wilson(0, 0)
        self.assertEqual((p0, lo0, hi0), (0.0, 0.0, 1.0))


class TestBanditos(unittest.TestCase):
    def test_thompson_explota_mejor(self):
        rng = random.Random(2)
        pool = PR.BanditPool()
        for name in "ABC":
            pool.add(name)
        pool.sync("A", 100, 90)
        pool.sync("B", 100, 50)
        pool.sync("C", 100, 10)
        counts = {}
        for _ in range(500):
            pick = pool.select("thompson", rng)
            counts[pick] = counts.get(pick, 0) + 1
        # A (mejor) debe salir más que C
        self.assertGreater(counts.get("A", 0), counts.get("C", 0))

    def test_ucb1(self):
        pool = PR.BanditPool()
        pool.add("x")
        pool.add("y")
        pool.sync("x", 10, 9)
        pool.sync("y", 10, 5)
        pick = pool.select("ucb1")
        self.assertIn(pick, ("x", "y"))

    def test_record_y_ranked(self):
        pool = PR.BanditPool()
        pool.add("s")
        for _ in range(5):
            pool.record("s", True)
        pool.record("s", False)
        rows = pool.ranked()
        self.assertEqual(rows[0]["attempts"], 6)
        self.assertEqual(rows[0]["successes"], 5)


class TestMontecarlo(unittest.TestCase):
    def test_estimación(self):
        rng = random.Random(3)
        p, lo, hi, n = PR.monte_carlo(lambda: rng.random() < 0.25, n=8000, rng=rng)
        self.assertAlmostEqual(p, 0.25, delta=0.02)
        self.assertEqual(n, 8000)
        self.assertLess(lo, p)
        self.assertLess(p, hi)

    def test_con_rng_param(self):
        p, *_ = PR.monte_carlo(lambda r: r.random() < 0.5, n=4000,
                               rng=random.Random(4))
        self.assertAlmostEqual(p, 0.5, delta=0.03)


class TestEstadística(unittest.TestCase):
    def test_expected_value(self):
        self.assertAlmostEqual(PR.expected_value([10, -2], [0.5, 0.5]), 4.0)
        self.assertAlmostEqual(PR.expected_value([3, 4, 5]), 4.0)

    def test_entropy(self):
        self.assertAlmostEqual(PR.entropy([0.5, 0.5]), 1.0)
        self.assertAlmostEqual(PR.entropy([1.0]), 0.0)

    def test_bayes_factor(self):
        bf = PR.bayes_factor(9, 10, 1, 10)
        self.assertGreater(bf, 1.0)


if __name__ == "__main__":
    unittest.main()
