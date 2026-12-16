"""Integration tests for the command-line interface."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "nail_growth.py"
EXAMPLE = ROOT / "examples" / "measurements.csv"


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmpdir = Path(self._tmp.name)

    def _run(self, *args: str, use_module: bool = False) -> subprocess.CompletedProcess[str]:
        command = [sys.executable]
        if use_module:
            command += ["-m", "nail_growth"]
        else:
            command.append(str(SCRIPT))
        return subprocess.run(
            command + list(args),
            cwd=str(ROOT),
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )

    def test_analyze_example_markdown(self) -> None:
        result = self._run("analyze", str(EXAMPLE))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("# Nail Growth Report", result.stdout)
        self.assertIn("## left-thumb", result.stdout)
        self.assertIn("## right-big-toe", result.stdout)
        self.assertIn("0.114 mm/day", result.stdout)
        self.assertIn("1.74 mm/month", result.stdout)

    def test_analyze_json_and_nail_filter(self) -> None:
        result = self._run(
            "analyze",
            str(EXAMPLE),
            "--nail",
            "left-thumb",
            "--format",
            "json",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(len(payload["nails"]), 1)
        nail = payload["nails"][0]
        self.assertEqual(nail["nail_id"], "left-thumb")
        self.assertAlmostEqual(nail["rate_mm_per_day"], 0.1142857, places=5)
        self.assertEqual(nail["quality"], "good")

    def test_analyze_writes_output_file(self) -> None:
        output = self.tmpdir / "report.md"
        result = self._run("analyze", str(EXAMPLE), "--output", str(output))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("# Nail Growth Report", output.read_text(encoding="utf-8"))

    def test_module_entry_point(self) -> None:
        result = self._run(
            "analyze",
            str(EXAMPLE),
            "--nail",
            "right-big-toe",
            "--format",
            "json",
            use_module=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["nails"][0]["nail_type"], "toe")

    def test_calibrate_json(self) -> None:
        result = self._run(
            "calibrate",
            "--reference-mm",
            "20",
            "--reference-pixels",
            "400",
            "--nail-pixels",
            "240",
            "--growth-pixels",
            "40",
            "--format",
            "json",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertAlmostEqual(payload["mm_per_pixel"], 0.05)
        self.assertAlmostEqual(payload["nail_length_mm"], 12.0)
        self.assertAlmostEqual(payload["growth_mm"], 2.0)

    def test_invalid_csv_returns_exit_code_2(self) -> None:
        bad = self.tmpdir / "bad.csv"
        bad.write_text("date,nail_id\n2026-01-01,left-thumb\n", encoding="utf-8")
        result = self._run("analyze", str(bad))

        self.assertEqual(result.returncode, 2)
        self.assertTrue(result.stderr.startswith("error: "))
        self.assertIn("missing required column", result.stderr)

    def test_missing_nail_filter_returns_exit_code_2(self) -> None:
        result = self._run(
            "analyze",
            str(EXAMPLE),
            "--nail",
            "not-a-nail",
            "--format",
            "json",
        )

        self.assertEqual(result.returncode, 2)
        self.assertIn("No measurements found", result.stderr)


if __name__ == "__main__":
    unittest.main()
