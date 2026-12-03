#!/usr/bin/env python3
"""Suite completa de verificación de MOTOR.

Uso:
    python3 tools/run_suite.py            # suite rápida (unittest, ~5 s)
    python3 tools/run_suite.py --full     # + expedición de 500 y suites de familias
"""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    full = "--full" in sys.argv
    t0 = time.time()
    print("=" * 70)
    print("MOTOR — suite de verificación")
    print("=" * 70)

    # 1) Unit tests
    loader = unittest.TestLoader()
    suite = loader.discover("tests", top_level_dir=".")
    runner = unittest.TextTestRunner(verbosity=1)
    result = runner.run(suite)
    if not result.wasSuccessful():
        return 1

    # 2) Expedición de aprendizaje (el corazón del sistema)
    from engine.config import Config
    from engine.orchestrator import Motor
    import tempfile
    tmp = tempfile.mkdtemp()
    cfg = Config(Path(tmp) / "c.json")
    cfg.set("engine.db_path", str(Path(tmp) / "m.db"))
    n = 500 if full else 200
    m = Motor(cfg, seed=2026)
    summary = m.expedition(n, use_llm=False)
    print(f"\nexpedición({n}): solved {summary['solved']}/{summary['iterations']} "
          f"failed {summary['failed']} skipped {summary['skipped']} "
          f"evolved {summary['evolved']} en {summary['elapsed_s']} s")
    st = m.stats()
    print("ledger de solvers:")
    for row in sorted(st["solvers"], key=lambda s: -s["attempts"]):
        acc = row["successes"] / row["attempts"] * 100
        print(f"  {row['name']:<16} {row['successes']:>3}/{row['attempts']:<3} ({acc:5.1f}%)")
    if summary["solved"] < summary["iterations"] * 0.95:
        print("AVISO: tasa de éxito < 95%")
        return 1

    # 3) Suite de familias (solo en --full)
    if full:
        from engine import explorer as E
        total = ok = 0
        for seed in (5, 77):
            ex = E.Explorer(m.knowledge, seed=seed)
            batch = ex.generate_batch(120)
            for p in batch:
                res = m.solve_from_payload(p)
                total += 1
                if res.ok and m._grade(p, res):
                    ok += 1
        print(f"\nfamilias por pipeline (seeds 5/77): {ok}/{total}")
        if ok < total * 0.97:
            print("AVISO: tasa de familias < 97%")
            return 1

    print(f"\nTODO VERDE en {time.time() - t0:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
