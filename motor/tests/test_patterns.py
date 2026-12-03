"""Tests del análisis de secuencias/patrones."""
import unittest

from engine import patterns as P


class TestSecuencias(unittest.TestCase):
    def _sig(self, text, expect):
        hyps = P.analyze_sequence(P.parse_sequence_text(text))
        self.assertTrue(hyps, f"sin hipótesis para {text!r}")
        self.assertTrue(hyps[0].next_terms, f"sin extensión para {text!r}")
        self.assertEqual(int(hyps[0].next_terms[0]), expect,
                         f"{text!r}: got {hyps[0].next_terms[0]}, want {expect}")

    def test_clásicas(self):
        self._sig("1, 4, 9, 16, 25, 36", 49)          # cuadrados (known)
        self._sig("1, 2, 4, 8, 16", 32)               # geométrica
        self._sig("2, 6, 12, 20, 30", 42)             # n(n+1)
        self._sig("1, 1, 2, 3, 5, 8, 13", 21)         # fibonacci
        self._sig("3, 5, 7, 9, 11", 13)               # aritmética
        self._sig("1, 3, 6, 10, 15", 21)              # triangulares
        self._sig("1, 2, 6, 24, 120", 720)            # factoriales
        self._sig("1, 8, 27, 64", 125)                # cubos
        self._sig("2, 3, 5, 7, 11, 13", 17)           # primos
        self._sig("100, 95, 90, 85, 80", 75)
        self._sig("7, 7, 7, 7", 7)
        self._sig("1, 10, 100, 1000", 10000)
        self._sig("3, 6, 11, 18, 27", 38)
        self._sig("4, 9, 16, 25, 36", 49)

    def test_ambigua_no_sobreajusta(self):
        # 2,0,-2,0,… : la polinómica de grado alto overfitea; debe ganar la recurrencia
        self._sig("2, 0, -2, 0, 2, 0, -2, 0, 2, 0, -2", 0)

    def test_periodica(self):
        hyps = P.analyze_sequence(P.parse_sequence_text("1, 0, -1, 0, 1, 0, -1"))
        self.assertTrue(hyps)
        kinds = {h.kind for h in hyps}
        self.assertTrue(kinds & {"periodic", "recurrence", "interleaved"})

    def test_parse_texto(self):
        terms = P.parse_sequence_text("La secuencia es: 3, 5, 7, 9, … ¿sigue?")
        self.assertEqual(terms[:4], [3, 5, 7, 9])
        terms = P.parse_sequence_text("2 4 6 8")
        self.assertEqual(terms[:4], [2, 4, 6, 8])

    def test_holdout_polinomio(self):
        # grado 2 con 6 términos → identificable
        self._sig("5, 8, 13, 20, 29, 40", 53)  # n²+4? 1+4=5,4+4=8,9+4=13,16+4=20,25+4=29,36+4=40,49+4=53


class TestRecurrencias(unittest.TestCase):
    def test_fib_like(self):
        hyps = P.analyze_sequence([2, 3, 5, 8, 13, 21, 34])
        self.assertTrue(hyps)
        self.assertEqual(int(hyps[0].next_terms[0]), 55)

    def test_orden_superior(self):
        # a(n) = 2a(n-1) + a(n-2): 1, 2, 5, 12, 29, 70
        terms = [1, 2, 5, 12, 29, 70]
        hyps = P.analyze_sequence(terms)
        self.assertTrue(hyps)
        self.assertEqual(int(hyps[0].next_terms[0]), 169)


if __name__ == "__main__":
    unittest.main()
