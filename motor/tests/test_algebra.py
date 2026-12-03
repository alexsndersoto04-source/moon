"""Tests del solver algebraico exacto: grados 1-12, sistemas, diofánticas."""
import random
import unittest
from fractions import Fraction

from engine import algebra as A
from engine import expr as X


class TestGradosBajos(unittest.TestCase):
    def test_lineal(self):
        r = A.solve_equation_text("2x + 3 = 13")
        self.assertEqual(len(r["roots"]), 1)
        self.assertEqual(r["roots"][0]["exact"], "5")

    def test_cuadrática_racional(self):
        r = A.solve_equation_text("x^2 - 5x + 6 = 0")
        self.assertEqual(sorted(x["exact"] for x in r["roots"]), ["2", "3"])

    def test_cuadrática_irracional(self):
        r = A.solve_equation_text("x^2 + 2x - 26 = 0")
        self.assertEqual(len(r["roots"]), 2)
        for root in r["roots"]:
            self.assertIn("√", root["exact"])
        vals = sorted(float(x["value"]) for x in r["roots"])
        import math
        self.assertAlmostEqual(vals[0], -1 - 3 * math.sqrt(3), places=7)
        self.assertAlmostEqual(vals[1], -1 + 3 * math.sqrt(3), places=7)
        self.assertTrue(r["verification"]["ok"])

    def test_cuadrática_compleja(self):
        r = A.solve_equation_text("x^2 + x + 1 = 0")
        display = sorted(x["value"] for x in r["roots"])
        self.assertTrue(any("i" in d for d in display))
        self.assertTrue(r["verification"]["ok"])

    def test_cúbica(self):
        r = A.solve_equation_text("x^3 - 6x^2 + 11x - 6 = 0")
        self.assertEqual(sorted(x["exact"] for x in r["roots"]), ["1", "2", "3"])

    def test_cúbica_irreducible(self):
        r = A.solve_equation_text("x^3 - 2 = 0")
        self.assertEqual(len(r["roots"]), 3)
        self.assertTrue(r["verification"]["ok"])

    def test_cuartica(self):
        r = A.solve_equation_text("x^4 - 16 = 0")
        self.assertEqual(len(r["roots"]), 4)
        self.assertTrue(r["verification"]["ok"])
        display = " ".join(x["value"] for x in r["roots"])
        self.assertIn("2i", display)

    def test_multiplicidad(self):
        r = A.solve_equation_text("(x-2)^3 * (x+1) = 0")
        mults = {x["exact"]: x.get("multiplicity", 1) for x in r["roots"]}
        # raíz 2 con multiplicidad 3 (o su representación equivalente)
        total = sum(x.get("multiplicity", 1) for x in r["roots"])
        self.assertEqual(total, 4)

    def test_grado_alto(self):
        # producto de factores lineales: raíces 1..8 → grado 8
        coeffs = [Fraction(1)]
        for k in range(1, 9):
            coeffs = X.poly_mul(coeffs, [Fraction(-k), Fraction(1)])
        roots = A.solve_polynomial(coeffs)
        self.assertEqual(sum(r.multiplicity for r in roots), 8)
        vals = sorted(float(r.numeric().real) for r in roots)
        self.assertEqual(vals, [1, 2, 3, 4, 5, 6, 7, 8])
        for r in roots:
            self.assertLess(r.residual_rel, 1e-9)

    def test_sin_raíces_reales(self):
        r = A.solve_equation_text("x^2 + 1 = 0")
        self.assertTrue(all("i" in x["value"] for x in r["roots"]))


class TestSistemas(unittest.TestCase):
    def test_2x2(self):
        r = A.solve_equation_text("2x + 3y = 12; x - y = 1")
        self.assertEqual(r["status"], "unique")
        self.assertEqual(Fraction(r["solution"]["x"]), Fraction(3))
        self.assertEqual(Fraction(r["solution"]["y"]), Fraction(2))

    def test_signos(self):
        r = A.solve_equation_text("-3x - 3y = -18; 6x - y = 22")
        self.assertEqual(Fraction(r["solution"]["x"]), Fraction(4))
        self.assertEqual(Fraction(r["solution"]["y"]), Fraction(2))

    def test_fraccionario(self):
        r = A.solve_equation_text("1/2x + 3/2y = 10; 2x - y = 3")
        self.assertTrue(r["verification"]["ok"])
        sol = {k: Fraction(v) for k, v in r["solution"].items()}
        self.assertEqual(sol["x"] * Fraction(1, 2) + sol["y"] * Fraction(3, 2), Fraction(10))

    def test_inconsistente(self):
        r = A.solve_equation_text("x + y = 2; x + y = 5")
        self.assertEqual(r["status"], "inconsistent")

    def test_indefinido(self):
        r = A.solve_equation_text("x + y = 2; 2x + 2y = 4")
        self.assertEqual(r["status"], "infinite")

    def test_3x3(self):
        r = A.solve_equation_text("x + y + z = 6; 2x - y + 3z = 9; x + 2y - z = 2")
        self.assertEqual(r["status"], "unique")
        self.assertEqual(Fraction(r["solution"]["x"]), Fraction(1))
        self.assertEqual(Fraction(r["solution"]["y"]), Fraction(2))
        self.assertEqual(Fraction(r["solution"]["z"]), Fraction(3))


class TestDiofanticas(unittest.TestCase):
    def test_básica(self):
        sol = A.linear_diophantine(3, 5, 7)
        self.assertIsNotNone(sol)
        x0, y0, dx, dy = sol
        self.assertEqual(3 * x0 + 5 * y0, 7)
        self.assertEqual((dx, dy), (5, -3))

    def test_sin_solución(self):
        self.assertIsNone(A.linear_diophantine(2, 4, 5))

    def test_general(self):
        sol = A.linear_diophantine(6, 9, 3)
        x0, y0, dx, dy = sol
        for t in (-2, 0, 5):
            self.assertEqual(6 * (x0 + dx * t) + 9 * (y0 + dy * t), 3)


class TestAleatorio(unittest.TestCase):
    """Suite aleatoria con ground truth por construcción (semillas fijas)."""

    def _build(self, rng):
        n_rational = rng.randint(1, 6)
        n_surd = rng.choice([0, 0, 1])
        coeffs = [Fraction(1)]
        deg = 0
        for _ in range(n_rational):
            val = Fraction(rng.randint(-9, 9), rng.choice([1, 1, 2]))
            coeffs = X.poly_mul(coeffs, [Fraction(-val), Fraction(1)])
            deg += 1
        for _ in range(n_surd):
            p = Fraction(rng.randint(-4, 4))
            q = Fraction(rng.randint(1, 4), 2)
            s = rng.randint(2, 7)
            quad = p * p - q * q * Fraction(s)
            coeffs = X.poly_mul(coeffs, [quad, Fraction(-2 * p), Fraction(1)])
            deg += 2
        coeffs = X.poly_scale(coeffs, Fraction(rng.choice([1, 2])))
        return coeffs, deg

    def test_polinomios_aleatorios(self):
        for seed in (7, 42):
            rng = random.Random(seed)
            for _ in range(60):
                coeffs, deg = self._build(rng)
                res = A.solve_polynomial(coeffs)
                self.assertEqual(sum(r.multiplicity for r in res), deg)
                for r in res:
                    self.assertLess(r.residual_rel, 1e-9)

    def test_sistemas_aleatorios(self):
        rng = random.Random(99)
        for _ in range(80):
            vars_ = ["x", "y"]
            sol = {v: Fraction(rng.randint(-9, 9)) for v in vars_}
            rows = []
            for _ in range(20):
                cand = {v: Fraction(rng.randint(-6, 6)) for v in vars_}
                rows.append(cand)
                if len(rows) == 2 and (rows[0]["x"] * rows[1]["y"]
                                       - rows[0]["y"] * rows[1]["x"]) != 0:
                    break
            else:
                continue
            if len(rows) < 2:
                continue
            eqs = []
            for coefs in rows:
                rhs = sum(coefs[v] * sol[v] for v in vars_)
                terms = []
                for v in vars_:
                    c = coefs[v]
                    if c == 0:
                        continue
                    cs = f"-{abs(c)}" if c < 0 else ("" if c == 1 else str(c))
                    terms.append(f"{cs}{v}" if not terms or c > 0 else f"- {abs(c)}{v}")
                lhs = " + ".join(terms).replace("+ -", "- ")
                eqs.append(f"{lhs} = {rhs}")
            d = A.solve_equation_text("; ".join(eqs))
            self.assertEqual(d["status"], "unique")
            got = {k: Fraction(v) for k, v in d["solution"].items()}
            self.assertEqual(got, sol)


if __name__ == "__main__":
    unittest.main()
