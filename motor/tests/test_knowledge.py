"""Tests del store de conocimiento persistente (SQLite)."""
import tempfile
import unittest
from pathlib import Path

from engine.knowledge import Knowledge


class TestKnowledge(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.k = Knowledge(Path(self._tmp.name) / "test.db")

    def tearDown(self):
        self._tmp.cleanup()

    def test_problemas_dedup(self):
        fp = self.k.fingerprint("dominio", "2+2 = ?")
        self.k.add_problem(fp, "dominio", 0.3, "2+2 = ?", {"answer": "4"})
        self.assertTrue(self.k.problem_exists(fp))
        dup = self.k.add_problem(fp, "dominio", 0.3, "2+2 = ?", {"answer": "4"})
        self.assertEqual(self.k.count_problems(), 1)

    def test_fingerprint_estable(self):
        f1 = self.k.fingerprint("teoria_numeros", "factoriza 60")
        f2 = self.k.fingerprint("teoria_numeros", "factoriza 60")
        f3 = self.k.fingerprint("teoria_numeros", "factoriza 61")
        self.assertEqual(f1, f2)
        self.assertNotEqual(f1, f3)

    def test_intentos_y_stats(self):
        for i in range(5):
            self.k.record_attempt("eq", "exacto", f"x={i}", str(i),
                                  verified=True, correct=(i % 2 == 0),
                                  confidence=0.9, duration_ms=3)
        stats = self.k.attempt_stats()
        self.assertEqual(stats["total"], 5)
        self.assertEqual(stats["verified"], 5)
        self.assertEqual(stats["correct"], 3)   # i=0,2,4
        self.assertEqual(len(self.k.recent_attempts(3)), 3)

    def test_solvers(self):
        self.k.solver_record("algebra.exact", True, 10)
        self.k.solver_record("algebra.exact", True, 10)
        self.k.solver_record("patterns", False, 5)
        stats = {s["name"]: s for s in self.k.solver_stats()}
        self.assertEqual(stats["algebra.exact"]["attempts"], 2)
        self.assertEqual(stats["algebra.exact"]["successes"], 2)
        self.assertEqual(stats["patterns"]["successes"], 0)

    def test_hipotesis(self):
        self.k.hypothesis_record("known", True)
        self.k.hypothesis_record("known", True)
        self.k.hypothesis_record("polynomial", False)
        stats = self.k.hypothesis_stats()
        self.assertEqual(stats["known"], (2, 0))
        self.assertEqual(stats["polynomial"], (0, 1))

    def test_patrones_y_heuristicas(self):
        pid = self.k.pattern_add("fibonacci", "a(n)=a(n-1)+a(n-2)", support=12)
        self.assertGreater(pid, 0)
        self.k.pattern_record(pid, True)
        self.k.heuristic_add("siempre verificar sustituyendo", "algebra")
        self.assertEqual(len(self.k.patterns_list()), 1)
        self.assertEqual(len(self.k.heuristics_list()), 1)

    def test_cache_llm(self):
        msgs = [{"role": "user", "content": "hola"}]
        key = self.k.cache_key("openrouter", "modelo", 0.7, msgs)
        self.assertIsNone(self.k.cache_get(key))
        self.k.cache_set(key, "openrouter", "modelo", "respuesta")
        self.assertEqual(self.k.cache_get(key), "respuesta")
        self.k.usage_record("openrouter", "modelo", "chat", 10, 20, False, 120)
        usage = self.k.usage_stats()
        self.assertEqual(usage["calls"], 1)

    def test_export_import(self):
        fp = self.k.fingerprint("d", "s")
        self.k.add_problem(fp, "d", 0.5, "s", {"answer": "1"})
        self.k.solver_record("x", True, 1)
        data = self.k.export_json()
        k2 = Knowledge(Path(self._tmp.name) / "otro.db")
        k2.import_json(data)
        self.assertTrue(k2.problem_exists(fp))
        self.assertEqual(k2.count_problems(), 1)

    def test_dashboard(self):
        fp = self.k.fingerprint("d1", "s1")
        self.k.add_problem(fp, "d1", 0.5, "s1", {})
        self.k.update_problem(fp, status="verified")
        self.k.record_attempt("eq", "m", "s", "a", verified=True, correct=True)
        dash = self.k.dashboard()
        self.assertEqual(dash["problems_total"], 1)
        self.assertEqual(dash["problems_verified"], 1)
        self.assertEqual(dash["attempts"]["total"], 1)

    def test_update_problem(self):
        fp = self.k.fingerprint("d", "s")
        self.k.add_problem(fp, "d", 0.5, "s", {})
        self.k.update_problem(fp, status="verified", solved_by="algebra.exact",
                              answer="42", attempts=3)
        row = self.k.get_problem(fp)
        self.assertEqual(row["status"], "verified")
        self.assertEqual(row["solved_by"], "algebra.exact")
        self.assertEqual(row["answer"], "42")


if __name__ == "__main__":
    unittest.main()
