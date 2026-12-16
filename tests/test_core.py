"""Unit tests for nail growth calculations and CSV loading."""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nail_growth.core import (  # noqa: E402
    EDGE,
    FINGER,
    MARK,
    TOE,
    InputError,
    Measurement,
    analyze_measurements,
    calibrate,
    load_measurements,
)


class AnalysisTests(unittest.TestCase):
    def test_linear_growth_rate(self) -> None:
        measurements = [
            Measurement(date(2026, 1, 1), "left-thumb", 10.0, FINGER, EDGE),
            Measurement(date(2026, 1, 11), "left-thumb", 11.0, FINGER, EDGE),
            Measurement(date(2026, 1, 21), "left-thumb", 12.0, FINGER, EDGE),
            Measurement(date(2026, 1, 31), "left-thumb", 13.0, FINGER, EDGE),
        ]
        [analysis] = analyze_measurements(measurements)

        self.assertAlmostEqual(analysis.rate_mm_per_day or 0, 0.1)
        self.assertAlmostEqual(analysis.rate_mm_per_week or 0, 0.7)
        self.assertAlmostEqual(analysis.rate_mm_per_month or 0, 0.1 * 30.4375)
        self.assertAlmostEqual(analysis.r_squared or 0, 1.0)
        self.assertAlmostEqual(analysis.growth_mm, 3.0)
        self.assertEqual(analysis.valid_days, 30)
        self.assertEqual(analysis.quality, "good")
        self.assertEqual(analysis.reference_mm_per_month, 3.47)
        self.assertEqual(analysis.warnings, ())

    def test_trimmed_interval_is_excluded(self) -> None:
        measurements = [
            Measurement(date(2026, 1, 1), "left-index", 12.0, FINGER, EDGE),
            Measurement(date(2026, 1, 8), "left-index", 12.7, FINGER, EDGE),
            Measurement(
                date(2026, 1, 15),
                "left-index",
                11.2,
                FINGER,
                EDGE,
                trimmed=True,
            ),
            Measurement(date(2026, 1, 22), "left-index", 11.9, FINGER, EDGE),
            Measurement(date(2026, 1, 29), "left-index", 12.6, FINGER, EDGE),
        ]
        [analysis] = analyze_measurements(measurements)

        self.assertEqual(
            [interval.included for interval in analysis.intervals],
            [True, False, True, True],
        )
        self.assertEqual(analysis.intervals[1].reason, "marked as trimmed")
        self.assertEqual(len(analysis.segments), 2)
        self.assertAlmostEqual(analysis.rate_mm_per_day or 0, 0.1)
        self.assertEqual(analysis.valid_days, 21)
        self.assertAlmostEqual(analysis.growth_mm, 2.1)
        self.assertEqual(analysis.quality, "fair")
        self.assertTrue(
            any("marked as trimmed" in warning for warning in analysis.warnings)
        )
        self.assertTrue(
            any("duration-weighted average" in warning for warning in analysis.warnings)
        )

    def test_unflagged_negative_change_is_excluded(self) -> None:
        measurements = [
            Measurement(date(2026, 1, 1), "left-index", 12.0, FINGER, EDGE),
            Measurement(date(2026, 1, 8), "left-index", 12.7, FINGER, EDGE),
            Measurement(date(2026, 1, 15), "left-index", 11.2, FINGER, EDGE),
            Measurement(date(2026, 1, 22), "left-index", 11.9, FINGER, EDGE),
        ]
        [analysis] = analyze_measurements(measurements)

        self.assertFalse(analysis.intervals[1].included)
        self.assertIn("length decreased", analysis.intervals[1].reason)
        self.assertAlmostEqual(analysis.rate_mm_per_day or 0, 0.1)
        self.assertEqual(len(analysis.segments), 2)

    def test_mark_method_is_not_reset_by_trimmed_flag(self) -> None:
        measurements = [
            Measurement(date(2026, 1, 1), "left-thumb", 3.0, FINGER, MARK),
            Measurement(
                date(2026, 1, 8),
                "left-thumb",
                3.7,
                FINGER,
                MARK,
                trimmed=True,
            ),
        ]
        [analysis] = analyze_measurements(measurements)

        self.assertTrue(analysis.intervals[0].included)
        self.assertAlmostEqual(analysis.rate_mm_per_day or 0, 0.1)
        self.assertEqual(analysis.quality, "preliminary")

    def test_single_measurement_is_insufficient(self) -> None:
        [analysis] = analyze_measurements(
            [Measurement(date(2026, 1, 1), "left-thumb", 10.0, TOE, MARK)]
        )

        self.assertIsNone(analysis.rate_mm_per_day)
        self.assertEqual(analysis.quality, "insufficient")
        self.assertEqual(analysis.reference_mm_per_month, 1.62)
        self.assertEqual(
            analysis.warnings, ("Only one measurement; add another dated photo.",)
        )

    def test_mixed_methods_for_one_nail_are_rejected(self) -> None:
        measurements = [
            Measurement(date(2026, 1, 1), "left-thumb", 10.0, FINGER, EDGE),
            Measurement(date(2026, 1, 8), "left-thumb", 10.8, FINGER, MARK),
        ]
        with self.assertRaisesRegex(InputError, "mixes methods"):
            analyze_measurements(measurements)

    def test_unknown_nail_filter_is_rejected(self) -> None:
        measurements = [
            Measurement(date(2026, 1, 1), "left-thumb", 10.0, FINGER, EDGE),
            Measurement(date(2026, 1, 8), "left-thumb", 10.8, FINGER, EDGE),
        ]
        with self.assertRaisesRegex(InputError, "No measurements found"):
            analyze_measurements(measurements, nails=["missing-nail"])


class CsvLoadingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmpdir = Path(self._tmp.name)

    def _write(self, content: str, name: str = "measurements.csv") -> Path:
        path = self.tmpdir / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_example_file_loads(self) -> None:
        result = load_measurements(ROOT / "examples" / "measurements.csv")

        self.assertEqual(len(result.measurements), 9)
        self.assertEqual(result.warnings, ())
        self.assertEqual(
            {item.nail_id for item in result.measurements},
            {"left-thumb", "right-big-toe"},
        )

    def test_optional_columns_use_defaults(self) -> None:
        path = self._write(
            "date,nail_id,length_mm\n"
            "2026-01-01,left-thumb,10.0\n"
            "2026-01-08,left-thumb,10.7\n"
        )
        result = load_measurements(path)

        self.assertEqual(len(result.warnings), 2)
        self.assertTrue(result.warnings[0].startswith("Column 'nail_type'"))
        self.assertTrue(result.warnings[1].startswith("Column 'method'"))
        first = result.measurements[0]
        self.assertEqual(first.nail_type, FINGER)
        self.assertEqual(first.method, EDGE)
        self.assertFalse(first.trimmed)

    def test_duplicate_date_is_rejected(self) -> None:
        path = self._write(
            "date,nail_id,length_mm\n"
            "2026-01-01,left-thumb,10.0\n"
            "2026-01-01,left-thumb,10.5\n"
        )
        with self.assertRaisesRegex(InputError, "duplicate measurement"):
            load_measurements(path)

    def test_missing_required_column_is_rejected(self) -> None:
        path = self._write("date,nail_id\n2026-01-01,left-thumb\n")
        with self.assertRaisesRegex(InputError, "missing required column"):
            load_measurements(path)

    def test_invalid_trimmed_value_is_rejected(self) -> None:
        path = self._write(
            "date,nail_id,length_mm,trimmed\n"
            "2026-01-01,left-thumb,10.0,maybe\n"
        )
        with self.assertRaisesRegex(InputError, "invalid trimmed value"):
            load_measurements(path)

    def test_invalid_date_is_rejected(self) -> None:
        path = self._write(
            "date,nail_id,length_mm\n"
            "01/02/2026,left-thumb,10.0\n"
        )
        with self.assertRaisesRegex(InputError, "invalid date"):
            load_measurements(path)


class CalibrationTests(unittest.TestCase):
    def test_converts_pixels_to_millimetres(self) -> None:
        result = calibrate(20.0, 400.0, nail_pixels=240.0, growth_pixels=40.0)

        self.assertAlmostEqual(result.mm_per_pixel, 0.05)
        self.assertAlmostEqual(result.pixels_per_mm, 20.0)
        self.assertAlmostEqual(result.nail_length_mm or 0, 12.0)
        self.assertAlmostEqual(result.growth_mm or 0, 2.0)

    def test_optional_pixels_may_be_omitted(self) -> None:
        result = calibrate(20.0, 400.0)
        self.assertIsNone(result.nail_length_mm)
        self.assertIsNone(result.growth_mm)

    def test_invalid_reference_is_rejected(self) -> None:
        with self.assertRaisesRegex(InputError, "reference_mm"):
            calibrate(0.0, 400.0)
        with self.assertRaisesRegex(InputError, "reference_pixels"):
            calibrate(20.0, 0.0)
        with self.assertRaisesRegex(InputError, "nail_pixels"):
            calibrate(20.0, 400.0, nail_pixels=-1.0)


if __name__ == "__main__":
    unittest.main()
