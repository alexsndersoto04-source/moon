"""Tests end-to-end del orquestador (resolver + explorar + expedición)."""
import tempfile
import unittest
from pathlib import Path

from engine.config import Config
from engine.orchestrator import Motor


def make_motor(seed=7) -> tuple[Motor, tempfile.TemporaryDirectory]:
    tmp = tempfile.TemporaryDirectory()
    cfg = Config(Path(tmp.name) / "config.json")
    cfg.set("engine.db_path", str(Path(tmp.name) / "motor.db"))
    return Motor(cfg, seed=seed), tmp


class TestResolver(unittest.TestCase):
    def setUp(self):
        self.m, self._tmp = make_motor()

    def tearDown(self):
        self._tmp.cleanup()

    def _solve(self, text):
        r = self.m.solve(text)
        self.assertTrue(r.ok, f"{text!r} → {r.error}")
        return r

    def test_ecuaciones(self):
        self.assertEqual(self._solve("x^2 - 5x + 6 = 0").answer, "2, 3")
        self.assertEqual(self._solve("2x + 3 = 13").answer, "5")
        r = self._solve("x(x-1) = 6")
        self.assertEqual(sorted(r.answer.split(", ")), ["-2", "3"])

    def test_sistemas(self):
        r = self._solve("2x + 3y = 12; x - y = 1")
        self.assertEqual(r.kind, "system")
        self.assertIn("x = 3", r.answer)
        self.assertIn("y = 2", r.answer)

    def test_secuencias(self):
        r = self._solve("1, 2, 4, 8, 16, ...")
        self.assertTrue(r.answer.startswith("32"))
        r = self._solve("1, 1, 2, 3, 5, 8, ...")
        self.assertTrue(r.answer.startswith("13"))

    def test_expresiones_y_aritmética(self):
        self.assertEqual(self._solve("sqrt(16) + 2*3^2").answer, "22")
        self.assertEqual(self._solve("el 20% de 85").answer, "17")
        r = self._solve("factoriza 360")
        self.assertEqual(r.answer, "2^3·3^2·5")

    def test_teoria_numeros(self):
        self.assertEqual(self._solve("es 97 primo?").answer, "sí")
        self.assertEqual(self._solve("2^100 mod 13").answer, "3")
        r = self._solve("5x ≡ 3 (mod 11)")
        self.assertEqual(r.answer, "5")

    def test_conteo(self):
        r = self._solve("¿Cuántos números de 3 cifras son pares?")
        self.assertEqual(r.answer, "450")

    def test_entrada_basura(self):
        r = self.m.solve("blah blah blah")
        self.assertFalse(r.ok)
        self.assertTrue(r.error)

    def test_verificación_en_resultados(self):
        r = self._solve("x^3 - 6x^2 + 11x - 6 = 0")
        self.assertTrue(r.verification.get("ok", True))
        self.assertGreaterEqual(r.confidence, 0.5)


class TestExplorarYAprender(unittest.TestCase):
    def setUp(self):
        self.m, self._tmp = make_motor(seed=21)

    def tearDown(self):
        self._tmp.cleanup()

    def test_explore_auto_solve(self):
        items = self.m.explore(8, auto_solve=True)
        self.assertEqual(len(items), 8)
        for it in items:
            self.assertIn("solve", it)
            self.assertTrue(it["solve"]["ok"],
                            f"{it['domain']}: {it['solve'].get('error')}")

    def test_expedition_aprende(self):
        events = []
        summary = self.m.expedition(40, use_llm=False, on_event=events.append)
        self.assertGreaterEqual(summary["iterations"], 38)
        self.assertGreater(summary["solved"], 30)
        self.assertGreaterEqual(len(events), 38)
        st = self.m.stats()
        self.assertGreater(st["attempts"]["total"], 0)
        self.assertGreater(st["problems_total"], 0)
        # los solvers quedan registrados con sus éxitos
        names = {s["name"] for s in st["solvers"]}
        self.assertTrue(names & {"algebra.exact", "patterns", "numbers.nt",
                                 "geometry", "logic", "comb", "prob"})

    def test_grading_detecta_respuesta_incorrecta(self):
        prob = self.m.explorer.generate("algebra_cuadratica", 0.6)
        res = self.m.solve_from_payload(prob)
        self.assertTrue(self.m._grade(prob, res))
        # envenenar la respuesta → debe detectar el error
        res.answer = "999999"
        self.assertFalse(self.m._grade(prob, res))

    def test_palabra_verbal_sin_llm_es_honesto(self):
        r = self.m.solve("Juan tiene el doble de la edad de Pedro; hace 4 años "
                         "la suma de sus edades era 26. ¿Qué edad tiene Juan?")
        # sin LLM configurado debe negarse con instrucciones, no inventar
        self.assertFalse(r.ok)
        self.assertIn("LLM", r.error)

    def test_stats_dash(self):
        self.m.explore(3)
        st = self.m.stats()
        self.assertEqual(st["problems_total"], 3)


if __name__ == "__main__":
    unittest.main()
