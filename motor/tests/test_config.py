"""Tests de la configuración (archivo JSON, permisos, env, enmascarado)."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from engine.config import Config


class TestConfig(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.cfg = Config(self.path)

    def tearDown(self):
        self._tmp.cleanup()

    def test_defaults(self):
        self.assertEqual(self.cfg.active_provider(), "")
        self.assertIn("db_path", self.cfg.get("engine"))
        self.assertTrue(self.cfg.get("engine.llm_cache"))

    def test_round_trip(self):
        self.cfg.set("ui.color", "#ff0000")
        self.cfg.set("engine.expedition_default_iters", 55)
        cfg2 = Config(self.path)
        self.assertEqual(cfg2.get("ui.color"), "#ff0000")
        self.assertEqual(cfg2.get("engine.expedition_default_iters"), 55)

    def test_permisos_600(self):
        self.cfg.set("ui.color", "x")
        mode = self.path.stat().st_mode & 0o777
        self.assertEqual(mode, 0o600)

    def test_proveedores(self):
        self.cfg.set_provider("groq", api_key="sk-test", model="m1",
                              enabled=True, temperature=0.3)
        self.cfg.set_active_provider("groq")
        cfg2 = Config(self.path)
        self.assertEqual(cfg2.active_provider(), "groq")
        self.assertEqual(cfg2.provider("groq")["api_key"], "sk-test")
        self.assertEqual(cfg2.provider("groq")["model"], "m1")
        self.assertEqual(cfg2.provider("groq")["temperature"], 0.3)

    def test_env_overrides(self):
        os.environ["MOTOR_API_GROQ"] = "sk-env"
        try:
            cfg = Config(self.path)
            self.assertEqual(cfg.provider("groq").get("api_key"), "sk-env")
        finally:
            del os.environ["MOTOR_API_GROQ"]

    def test_mask(self):
        masked = self.cfg.mask("sk-1234567890abcdef")
        self.assertNotIn("1234567890", masked)
        self.assertIn("sk-", masked)
        self.assertIn("•", masked)
        self.assertEqual(self.cfg.mask(""), "(sin clave)")
        self.assertEqual(self.cfg.mask("ab"), "a•")

    def test_db_path(self):
        self.cfg.set("engine.db_path", "data/test.db")
        db = self.cfg.db_path()
        self.assertTrue(str(db).endswith("data/test.db"))
        sub = Path(self._tmp.name) / "sub"
        self.cfg.set("engine.db_path", str(sub / "test.db"))
        self.assertEqual(str(self.cfg.db_path()), str(sub / "test.db"))

    def test_corrupt_file_fallback(self):
        self.path.write_text("{no json", encoding="utf-8")
        cfg = Config(self.path)
        self.assertIsInstance(cfg.data, dict)   # no revienta


if __name__ == "__main__":
    unittest.main()
