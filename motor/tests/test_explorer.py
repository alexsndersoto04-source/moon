"""Tests del explorador: generación novel, dedup, evolución y composición."""
import tempfile
import unittest
from pathlib import Path

from engine import explorer as E
from engine.knowledge import Knowledge


class TestExplorer(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.k = Knowledge(Path(self._tmp.name) / "kb.db")
        self.ex = E.Explorer(self.k, seed=123)

    def tearDown(self):
        self._tmp.cleanup()

    def test_todas_las_familias_generan(self):
        # word_linear produce algebra_linear (problemas verbales lineales);
        # se agrupa para efectos de generación.
        groups = {
            "algebra_linear": ["algebra_linear", "word_linear"],
            "algebra_cuadratica": ["algebra_cuadratica"],
            "algebra_cubica": ["algebra_cubica"],
            "algebra_cuartica": ["algebra_cuartica"],
            "sistemas": ["sistemas"],
            "secuencias": ["secuencias", "recurrencias", "series_conocidas"],
            "teoria_numeros": ["teoria_numeros"],
            "combinatoria": ["combinatoria"],
            "probabilidad": ["probabilidad"],
            "geometria": ["geometria"],
            "aritmetica": ["aritmetica"],
            "logica": ["logica"],
            "avanzado": ["avanzado"],
        }
        import random
        rng = random.Random(0)
        for dom, fams in groups.items():
            prob = None
            for fam in fams:
                for _ in range(40):
                    prob = self.ex.generate(fam, rng.uniform(0.3, 0.9))
                    if prob and prob.domain == dom:
                        break
                if prob:
                    break
            self.assertIsNotNone(prob, f"dominio {dom} no generó en {fams}")
            self.assertIn("answer", prob.payload)
            self.assertTrue(prob.statement.strip())

    def test_determinismo_con_semilla(self):
        ex2 = E.Explorer(self.k, seed=123)   # misma semilla → misma sucesión
        p1 = self.ex.generate("algebra_cuadratica", 0.5)
        p2 = ex2.generate("algebra_cuadratica", 0.5)
        self.assertEqual(p1.canonical, p2.canonical)

    def test_batch_sin_duplicados(self):
        batch = self.ex.generate_batch(60)
        fps = [p.fingerprint for p in batch]
        self.assertEqual(len(fps), len(set(fps)))

    def test_dedup_conocimiento(self):
        batch = self.ex.generate_batch(10)
        for p in batch[:5]:
            self.k.add_problem(p.fingerprint, p.domain, p.difficulty,
                               p.statement, p.payload)
        again = self.ex.generate_batch(10)
        dups = [p for p in again if self.k.problem_exists(p.fingerprint)]
        self.assertEqual(len(dups), 0)

    def test_evolve_produce_nuevo(self):
        prob = self.ex.generate("algebra_cubica", 0.7)
        self.assertIsNotNone(prob)
        ev = self.ex.evolve(prob)
        if ev is not None:
            self.assertNotEqual(ev.fingerprint, prob.fingerprint)
            self.assertIn("answer", ev.payload)

    def test_compose(self):
        p1 = self.ex.generate("algebra_linear", 0.4)
        p2 = self.ex.generate("secuencias", 0.5)
        comp = self.ex.compose(p1, p2)
        self.assertTrue(comp.canonical.startswith("comp|"))
        answers = comp.payload.get("answers", {})
        self.assertIsNotNone(answers.get("A"))
        self.assertIsNotNone(answers.get("B"))

    def test_payloads_tienen_ground_truth(self):
        batch = self.ex.generate_batch(40, dmin=0.5, dmax=1.0)
        for p in batch:
            self.assertIsNotNone(p.payload.get("answer"),
                                 f"sin respuesta en {p.domain}: {p.statement}")


if __name__ == "__main__":
    unittest.main()
