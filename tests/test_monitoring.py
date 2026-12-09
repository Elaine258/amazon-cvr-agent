import json
import unittest
from pathlib import Path

from app.monitoring import scan
from app.simulation import DIMENSIONS, catalog, evidence, series


SETTINGS = {"history_window": 8, "min_history": 5, "min_sessions": 100}


def observation(asin, cycle, sessions, units, **overrides):
    return {
        "asin": asin,
        "cycle": cycle,
        "marketplace": "US",
        "sessions_basis": "detail_page_sessions",
        "units_basis": "ordered_units",
        "period_grain": "day",
        "sessions": sessions,
        "units": units,
        **overrides,
    }


class MonitoringTests(unittest.TestCase):
    def test_baseline_limit_and_impact_use_correct_periods_and_denominator(self):
        history = [
            {asin: observation(asin, cycle, 100, units) for asin in "ABCD"}
            for cycle, units in enumerate([18, 20, 19, 21, 22], start=4)
        ]
        current = {
            "A": observation("A", 9, 1000, 120),
            "B": observation("B", 9, 300, 27),
            "C": observation("C", 9, 500, None),
            "D": observation("D", 9, 200, 40),
        }
        history.extend([current, {"A": observation("A", 10, 100, 99)}])
        report = scan(current, history, SETTINGS)
        self.assertEqual(report["summary"]["total_sessions"], 2000)
        self.assertEqual(report["summary"]["comparable_sessions"], 1500)
        self.assertAlmostEqual(report["summary"]["cvr"], 187 / 1500)
        self.assertEqual([row["asin"] for row in report["ranked"]], ["A", "B"])
        first, second = report["ranked"]
        self.assertEqual([first["priority"], second["priority"]], [1, 2])
        self.assertEqual(first["history_points"], 5)
        self.assertAlmostEqual(first["cvr"], 0.12)
        self.assertAlmostEqual(first["baseline"], 0.20)
        self.assertAlmostEqual(first["average_moving_range"], 0.015)
        self.assertAlmostEqual(first["lcl"], 0.20 - 2.66 * 0.015)
        self.assertAlmostEqual(first["contribution"], 1000 / 2000 * (0.20 - 0.12))
        self.assertEqual(report["summary"]["normal"], 1)
        self.assertEqual(report["summary"]["insufficient"], 1)

    def test_skips_wrong_scopes_and_handles_sparse_history(self):
        history = [{"A": observation("A", cycle, 100, 11)} for cycle in (1, 3, 5, 7, 9)]
        current = {
            "A": observation("A", 10, 100, 3),
            "B": observation("B", 10, 600, 72, sessions_basis="page_views"),
            "C": observation("C", 10, 50, 12),
            "D": observation("D", 10, 100, 120),
        }
        report = scan(current, history, {**SETTINGS, "history_window": 10})
        self.assertEqual(report["ranked"], [])
        self.assertEqual(
            [entry["quality_code"] for entry in report["rows"]],
            ["short_history", "invalid_sessions", "low_volume", "short_history"],
        )
        self.assertEqual(report["summary"]["total_sessions"], 250)
        self.assertEqual(report["rows"][-1]["cvr"], 1.2)

    def test_lower_limit_is_clamped_and_comparison_is_strict(self):
        history = [
            {"A": observation("A", cycle, 100, units)}
            for cycle, units in enumerate([1, 15, 2, 13, 1])
        ]
        row = scan({"A": observation("A", 5, 200, 0)}, history, SETTINGS)["rows"][0]
        self.assertEqual(row["lcl"], 0)
        self.assertEqual(row["status"], "normal")

    def test_rank_breaks_equal_impact_by_duration_then_asin(self):
        history = [
            {asin: observation(asin, cycle, 1000, 100) for asin in "ABCD"}
            for cycle in range(1, 9)
        ]
        current = {asin: observation(asin, 9, 1000, 50 if asin != "D" else 40) for asin in "ABCD"}
        episodes = {
            asin: {
                "opened_cycle": 6, "opening_cvr": 0.05, "reference_cvr": 0.10, "reference_lcl": 0.10,
                "reference_history_points": 5, "reference_moving_range": 0.0, "reference_min_sessions": 100,
            }
            for asin in "CB"
        }
        ranked = scan(current, history, SETTINGS, episodes=episodes)["ranked"]
        self.assertEqual([row["asin"] for row in ranked], ["D", "B", "C", "A"])
        self.assertEqual([row["episode"]["duration_cycles"] for row in ranked], [1, 4, 4, 1])
        self.assertEqual(ranked[1]["contribution"], ranked[-1]["contribution"])

    def test_simulation_is_reproducible(self):
        self.assertEqual(len(catalog(42)), 100)
        self.assertEqual(set(catalog(42)), set(series(42, 12)))
        self.assertEqual(series(42, 12), series(42, 12))
        self.assertNotEqual(series(42, 12), series(43, 12))
        self.assertNotEqual(series(42, 12), series(42, 13))
        self.assertEqual(evidence(42, "SIM0000002", 12, "content"), evidence(42, "SIM0000002", 12, "content"))

    def test_simulated_operating_scenarios_match_the_independent_eval(self):
        file = Path(__file__).resolve().parents[1] / "eval_truth.json"
        truth = json.loads(file.read_text(encoding="utf-8"))
        seed = truth["seed"]
        maximum = max(case["cycle"] for case in truth["cases"])
        snapshots = [series(seed, cycle) for cycle in range(maximum + 1)]
        scans = {
            cycle: scan(snapshots[cycle], snapshots[:cycle], truth["settings"])
            for cycle in {case["cycle"] for case in truth["cases"]}
        }
        self.assertEqual(scans[11]["ranked"], [])
        self.assertEqual([row["asin"] for row in scans[12]["ranked"][:3]], [
            "SIM0000001", "SIM0000002", "SIM0000005",
        ])
        for case in truth["cases"]:
            asin, cycle = case["asin"], case["cycle"]
            with self.subTest(asin=asin, cycle=cycle):
                row = next(record for record in scans[cycle]["rows"] if record["asin"] == asin)
                self.assertEqual(row["status"], case["expected_monitor_status"])
                signals = {
                    dimension: {item["facts"]["signal"] for item in evidence(seed, asin, cycle, dimension)}
                    for dimension in DIMENSIONS
                }
                supported = {dimension for dimension, values in signals.items() if values == {"risk"}}
                conflicts = {dimension for dimension, values in signals.items() if {"risk", "counter"} <= values}
                self.assertEqual(supported, set(case["expected_supported_dimensions"]))
                self.assertEqual(conflicts, set(case.get("expected_conflicting_dimensions", [])))
                for dimension in case.get("expected_counter_dimensions", []):
                    self.assertIn("counter", signals[dimension])


if __name__ == "__main__":
    unittest.main()
