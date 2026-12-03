"""Tests del parser/evaluador exacto y la capa polinómica."""
import unittest
from fractions import Fraction

from engine import expr as X


class TestTokenizerParser(unittest.TestCase):
    def test_aritmética_exacta(self):
        self.assertEqual(X.evaluate("2 + 3*4"), Fraction(14))
        self.assertEqual(X.evaluate("(2 + 3)*4"), Fraction(20))
        self.assertEqual(X.evaluate("1/3 + 1/6"), Fraction(1, 2))
        self.assertEqual(X.evaluate("7 % 3"), Fraction(1))
        self.assertEqual(X.evaluate("2**10"), Fraction(1024))
        self.assertEqual(X.evaluate("2^10"), Fraction(1024))

    def test_raices_y_funciones(self):
        self.assertEqual(X.evaluate("sqrt(16)"), Fraction(4))
        self.assertAlmostEqual(X.evaluate("sqrt(2)"), 1.4142135623730951)
        self.assertEqual(X.evaluate("abs(-5)"), Fraction(5))
        self.assertEqual(X.evaluate("min(3, 7)"), Fraction(3))
        self.assertEqual(X.evaluate("5!"), Fraction(120))

    def test_multiplicación_implícita(self):
        self.assertEqual(X.evaluate("2x" if False else "2*3"), Fraction(6))
        # formas humanas
        ast = X.parse("2(3+4)")
        self.assertEqual(X.eval_node(ast), Fraction(14))
        ast = X.parse("3·4")
        self.assertEqual(X.eval_node(ast), Fraction(12))

    def test_unicode(self):
        self.assertEqual(X.evaluate("x²".replace("x", "2")), Fraction(4))
        self.assertEqual(X.evaluate("3×4"), Fraction(12))
        self.assertEqual(X.evaluate("10÷2"), Fraction(5))
        self.assertEqual(X.evaluate("−5 + 8"), Fraction(3))
        self.assertEqual(X.evaluate("√9"), Fraction(3))
        n, _ = X.parse_equation_poly("x¹² - 1 = 0")
        self.assertEqual(X.poly_degree(n), 12)

    def test_errores_claros(self):
        with self.assertRaises(X.ExprError):
            X.evaluate("2 +")
        with self.assertRaises(X.ExprError):
            X.evaluate("1/0")
        with self.assertRaises(X.ExprError):
            X.evaluate("foo(3)")   # función desconocida → variable sin valor
        with self.assertRaises(X.ExprError):
            X.evaluate("sqrt(-1)")


class TestPolinomio(unittest.TestCase):
    def test_to_str_y_grado(self):
        p = X.parse("2x^2 + 3x - 5")
        num, den = X.to_poly(p, "x")
        self.assertEqual(X.poly_to_str(num), "2x^2 + 3x - 5")
        self.assertEqual(X.poly_degree(num), 2)
        self.assertEqual(den, [Fraction(1)])

    def test_operaciones(self):
        a, _ = X.to_poly(X.parse("x^2 - 1"), "x")
        b, _ = X.to_poly(X.parse("x + 1"), "x")
        prod = X.poly_mul(a, b)
        self.assertEqual(X.poly_to_str(prod), "x^3 + x^2 - x - 1")
        self.assertEqual(X.poly_to_str(X.poly_add(prod, [Fraction(1)])), "x^3 + x^2 - x")

    def test_divmod_exacto(self):
        a, _ = X.to_poly(X.parse("x^3 - 6x^2 + 11x - 6"), "x")
        b, _ = X.to_poly(X.parse("x - 2"), "x")
        q, r = X.poly_divmod(a, b)
        self.assertEqual(r, [Fraction(0)])
        self.assertEqual(X.poly_to_str(q), "x^2 - 4x + 3")

    def test_ecuación_normalizada(self):
        num, den = X.parse_equation_poly("x(x-1) = 6")
        self.assertEqual(X.poly_to_str(num), "x^2 - x - 6")
        num, den = X.parse_equation_poly("(x+1)(x-2) = 0")
        self.assertEqual(X.poly_to_str(num), "x^2 - x - 2")

    def test_variables_distintas(self):
        with self.assertRaises(X.ExprSyntaxError):
            X.to_poly(X.parse("x + y"), "x")


if __name__ == "__main__":
    unittest.main()
