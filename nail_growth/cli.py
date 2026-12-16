"""Command-line interface for nail growth tracking."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import __version__
from .core import (
    Calibration,
    InputError,
    NailAnalysis,
    analyze_measurements,
    calibrate,
    load_measurements,
)

DISCLAIMER = (
    "Estimates depend on photo calibration and measurement accuracy. "
    "This is not a medical diagnosis."
)


def _round(value: Optional[float], digits: int = 6) -> Optional[float]:
    return None if value is None else round(value, digits)


def _measurement_dict(measurement: Any) -> Dict[str, Any]:
    return {
        "date": measurement.date.isoformat(),
        "nail_id": measurement.nail_id,
        "nail_type": measurement.nail_type,
        "length_mm": measurement.length_mm,
        "method": measurement.method,
        "trimmed": measurement.trimmed,
        "note": measurement.note,
    }


def _interval_dict(interval: Any) -> Dict[str, Any]:
    return {
        "start_date": interval.start_date.isoformat(),
        "end_date": interval.end_date.isoformat(),
        "days": interval.days,
        "start_mm": _round(interval.start_mm, 4),
        "end_mm": _round(interval.end_mm, 4),
        "growth_mm": _round(interval.growth_mm, 4),
        "rate_mm_per_day": _round(interval.rate_mm_per_day),
        "included": interval.included,
        "reason": interval.reason,
    }


def _segment_dict(segment: Any) -> Dict[str, Any]:
    return {
        "start_date": segment.start_date.isoformat(),
        "end_date": segment.end_date.isoformat(),
        "days": segment.days,
        "growth_mm": _round(segment.growth_mm, 4),
        "slope_mm_per_day": _round(segment.slope_mm_per_day),
        "r_squared": _round(segment.r_squared),
        "points": segment.points,
    }


def _analysis_dict(analysis: NailAnalysis) -> Dict[str, Any]:
    return {
        "nail_id": analysis.nail_id,
        "nail_type": analysis.nail_type,
        "method": analysis.method,
        "measurements": [_measurement_dict(item) for item in analysis.updates],
        "span_days": analysis.span_days,
        "valid_days": analysis.valid_days,
        "growth_mm": _round(analysis.growth_mm, 4),
        "average_rate_mm_per_day": _round(analysis.average_rate_mm_per_day),
        "rate_mm_per_day": _round(analysis.rate_mm_per_day),
        "rate_mm_per_week": _round(analysis.rate_mm_per_week),
        "rate_mm_per_month": _round(analysis.rate_mm_per_month),
        "r_squared": _round(analysis.r_squared),
        "quality": analysis.quality,
        "intervals": [_interval_dict(item) for item in analysis.intervals],
        "segments": [_segment_dict(item) for item in analysis.segments],
        "warnings": list(analysis.warnings),
        "reference": {
            "mm_per_month": analysis.reference_mm_per_month,
            "source": analysis.reference_source,
        },
    }


def _analysis_report(analyses: Sequence[NailAnalysis], data_warnings: Sequence[str]) -> Dict[str, Any]:
    return {
        "schema_version": 1,
        "disclaimer": DISCLAIMER,
        "data_warnings": list(data_warnings),
        "nails": [_analysis_dict(item) for item in analyses],
    }


def _render_analysis_markdown(
    analyses: Sequence[NailAnalysis],
    data_warnings: Sequence[str],
) -> str:
    lines: List[str] = ["# Nail Growth Report", ""]
    if data_warnings:
        lines.append("## Data notes")
        lines.append("")
        lines.extend(f"- {warning}" for warning in data_warnings)
        lines.append("")

    for analysis in analyses:
        lines.append(f"## {analysis.nail_id}")
        lines.append("")
        lines.append(f"- Nail type: {analysis.nail_type}")
        lines.append(f"- Method: {analysis.method}")
        lines.append(f"- Measurements: {len(analysis.updates)}")
        lines.append(
            f"- Tracking span: {analysis.span_days} days "
            f"({analysis.updates[0].date.isoformat()} -> {analysis.updates[-1].date.isoformat()})"
        )
        lines.append(
            f"- Valid tracking: {analysis.valid_days} days, "
            f"{analysis.growth_mm:.2f} mm measured growth"
        )
        if analysis.rate_mm_per_day is None:
            lines.append("- Estimated rate: insufficient data")
        else:
            assert analysis.rate_mm_per_week is not None
            assert analysis.rate_mm_per_month is not None
            lines.append(
                f"- Estimated rate: {analysis.rate_mm_per_day:.3f} mm/day | "
                f"{analysis.rate_mm_per_week:.2f} mm/week | "
                f"{analysis.rate_mm_per_month:.2f} mm/month"
            )
        r_squared = "n/a" if analysis.r_squared is None else f"{analysis.r_squared:.3f}"
        lines.append(f"- Linear fit: R2 = {r_squared}")
        lines.append(f"- Quality: {analysis.quality}")
        type_label = "fingernails" if analysis.nail_type == "finger" else "toenails"
        lines.append(
            f"- Rough reference average: {analysis.reference_mm_per_month:.2f} mm/month "
            f"for adult {type_label} ({analysis.reference_source}); "
            "individual variation is large."
        )
        if analysis.warnings:
            lines.append("- Notes:")
            lines.extend(f"  - {warning}" for warning in analysis.warnings)
        else:
            lines.append("- Notes: none")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(DISCLAIMER)
    lines.append("")
    return "\n".join(lines)


def _render_calibration_markdown(result: Calibration) -> str:
    lines = [
        "# Photo Calibration",
        "",
        f"- Reference: {result.reference_mm:g} mm = {result.reference_pixels:g} px",
        f"- Scale: {result.mm_per_pixel:.5f} mm/px ({result.pixels_per_mm:.2f} px/mm)",
    ]
    if result.nail_pixels is not None and result.nail_length_mm is not None:
        lines.append(
            f"- Nail length: {result.nail_pixels:g} px = {result.nail_length_mm:.2f} mm"
        )
    if result.growth_pixels is not None and result.growth_mm is not None:
        lines.append(
            f"- Growth: {result.growth_pixels:g} px = {result.growth_mm:.2f} mm"
        )
    lines.append("")
    return "\n".join(lines)


def _write_output(text: str, output: Optional[str]) -> None:
    if output:
        with open(output, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    else:
        sys.stdout.write(text)


def _cmd_analyze(args: argparse.Namespace) -> int:
    loaded = load_measurements(args.input)
    analyses = analyze_measurements(loaded.measurements, nails=args.nails)
    if args.format == "json":
        text = json.dumps(
            _analysis_report(analyses, loaded.warnings),
            ensure_ascii=False,
            indent=2,
        ) + "\n"
    else:
        text = _render_analysis_markdown(analyses, loaded.warnings)
    _write_output(text, args.output)
    return 0


def _cmd_calibrate(args: argparse.Namespace) -> int:
    result = calibrate(
        reference_mm=args.reference_mm,
        reference_pixels=args.reference_pixels,
        nail_pixels=args.nail_pixels,
        growth_pixels=args.growth_pixels,
    )
    if args.format == "json":
        payload: Dict[str, Any] = {
            "schema_version": 1,
            "reference_mm": result.reference_mm,
            "reference_pixels": result.reference_pixels,
            "mm_per_pixel": result.mm_per_pixel,
            "pixels_per_mm": result.pixels_per_mm,
        }
        if result.nail_pixels is not None:
            payload["nail_pixels"] = result.nail_pixels
            payload["nail_length_mm"] = result.nail_length_mm
        if result.growth_pixels is not None:
            payload["growth_pixels"] = result.growth_pixels
            payload["growth_mm"] = result.growth_mm
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    else:
        text = _render_calibration_markdown(result)
    _write_output(text, args.output)
    return 0


def _add_output_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    parser.add_argument(
        "--output",
        metavar="PATH",
        help="Write the report to PATH instead of stdout.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nail-growth",
        description="Estimate nail growth speed from periodic measurements.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s " + __version__,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Analyze a measurements CSV and estimate growth rate.",
    )
    analyze_parser.add_argument(
        "input",
        help="Path to a UTF-8 CSV with measurements.",
    )
    analyze_parser.add_argument(
        "--nail",
        action="append",
        dest="nails",
        metavar="NAIL_ID",
        help="Limit the report to a nail_id; repeat to include several.",
    )
    _add_output_options(analyze_parser)
    analyze_parser.set_defaults(func=_cmd_analyze)

    calibrate_parser = subparsers.add_parser(
        "calibrate",
        help="Convert pixel measurements to millimetres using a reference object.",
    )
    calibrate_parser.add_argument(
        "--reference-mm",
        type=float,
        required=True,
        help="Real length of the reference object in millimetres.",
    )
    calibrate_parser.add_argument(
        "--reference-pixels",
        type=float,
        required=True,
        help="Length of the same reference object in pixels.",
    )
    calibrate_parser.add_argument(
        "--nail-pixels",
        type=float,
        help="Optional nail measurement in pixels.",
    )
    calibrate_parser.add_argument(
        "--growth-pixels",
        type=float,
        help="Optional growth change in pixels.",
    )
    _add_output_options(calibrate_parser)
    calibrate_parser.set_defaults(func=_cmd_calibrate)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
