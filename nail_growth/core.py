"""Calculation and data-loading logic for nail growth tracking."""
from __future__ import annotations

import csv
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

FINGER = "finger"
TOE = "toe"
EDGE = "edge"
MARK = "mark"

VALID_NAIL_TYPES = (FINGER, TOE)
VALID_METHODS = (EDGE, MARK)

# A small negative change can be ordinary photo/measurement noise. A larger
# drop is a reset (trim, break, or an obvious measurement error) and is not
# negative growth.
NEGATIVE_TOLERANCE_MM = 0.2
DAYS_PER_MONTH = 30.4375

# Reference averages from Yaemsiri et al. (2010), healthy young adults.
REFERENCE_MM_PER_MONTH = {FINGER: 3.47, TOE: 1.62}
REFERENCE_SOURCE = "Yaemsiri et al., J Eur Acad Dermatol Venereol, 2010"

NAIL_TYPE_ALIASES = {
    "finger": FINGER,
    "fingernail": FINGER,
    "hand": FINGER,
    "手指": FINGER,
    "toe": TOE,
    "toenail": TOE,
    "foot": TOE,
    "脚趾": TOE,
}
METHOD_ALIASES = {
    "edge": EDGE,
    "free_edge": EDGE,
    "length": EDGE,
    "mark": MARK,
    "dot": MARK,
}
TRUE_VALUES = {"1", "true", "t", "yes", "y", "是"}
FALSE_VALUES = {"", "0", "false", "f", "no", "n", "否"}

HEADER_ALIASES = {
    "date": ("date", "measurement_date", "observed_on"),
    "nail_id": ("nail_id", "nail"),
    "nail_type": ("nail_type", "type"),
    "length_mm": ("length_mm", "length", "nail_length_mm"),
    "method": ("method",),
    "trimmed": ("trimmed", "trim", "trimmed_before"),
    "note": ("note", "notes", "comment"),
}


class InputError(ValueError):
    """Raised when measurements or calibration inputs are invalid."""


@dataclass(frozen=True)
class Measurement:
    """One dated observation of one nail.

    For ``method == "edge"``, ``length_mm`` is the visible nail length from
    the cuticle to the free edge. For ``method == "mark"``, it is the distance
    from the cuticle to a small mark on the nail plate.
    """

    date: date
    nail_id: str
    length_mm: float
    nail_type: str = FINGER
    method: str = EDGE
    trimmed: bool = False
    note: str = ""


@dataclass(frozen=True)
class Interval:
    """Change between two consecutive observations."""

    start_date: date
    end_date: date
    days: int
    start_mm: float
    end_mm: float
    growth_mm: float
    rate_mm_per_day: float
    included: bool
    reason: str = ""


@dataclass(frozen=True)
class Segment:
    """A continuous period between resets, fitted with a linear trend."""

    start_date: date
    end_date: date
    days: int
    growth_mm: float
    slope_mm_per_day: float
    r_squared: Optional[float]
    points: int


@dataclass(frozen=True)
class NailAnalysis:
    """Summary and diagnostics for one nail."""

    nail_id: str
    nail_type: str
    method: str
    updates: Tuple[Measurement, ...]
    intervals: Tuple[Interval, ...]
    segments: Tuple[Segment, ...]
    span_days: int
    valid_days: int
    growth_mm: float
    average_rate_mm_per_day: Optional[float]
    rate_mm_per_day: Optional[float]
    rate_mm_per_week: Optional[float]
    rate_mm_per_month: Optional[float]
    r_squared: Optional[float]
    quality: str
    warnings: Tuple[str, ...]
    reference_mm_per_month: float
    reference_source: str = REFERENCE_SOURCE


@dataclass(frozen=True)
class LoadResult:
    measurements: Tuple[Measurement, ...]
    warnings: Tuple[str, ...]


@dataclass(frozen=True)
class Calibration:
    reference_mm: float
    reference_pixels: float
    mm_per_pixel: float
    pixels_per_mm: float
    nail_pixels: Optional[float] = None
    nail_length_mm: Optional[float] = None
    growth_pixels: Optional[float] = None
    growth_mm: Optional[float] = None


def _parse_date(raw: str, row_number: int) -> date:
    value = raw.strip()
    if not value:
        raise InputError(f"Row {row_number}: date is empty.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        pass
    try:
        return datetime.strptime(value, "%Y/%m/%d").date()
    except ValueError:
        raise InputError(
            f"Row {row_number}: invalid date {raw!r}; use YYYY-MM-DD."
        ) from None


def _parse_bool(raw: str, row_number: int) -> bool:
    value = raw.strip().casefold()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return False
    raise InputError(
        f"Row {row_number}: invalid trimmed value {raw!r}; use true or false."
    )


def _normalize_header(name: str) -> str:
    return name.strip().casefold().replace(" ", "_").replace("-", "_")


def _resolve_columns(fieldnames: Sequence[str]) -> Tuple[Dict[str, Optional[str]], List[str]]:
    normalized: Dict[str, str] = {}
    for raw_name in fieldnames:
        if raw_name is None:
            continue
        normalized_name = _normalize_header(raw_name)
        if normalized_name in normalized:
            raise InputError(f"Duplicate CSV column: {raw_name!r}.")
        normalized[normalized_name] = raw_name

    resolved: Dict[str, Optional[str]] = {}
    warnings: List[str] = []
    for field, candidates in HEADER_ALIASES.items():
        matches = [normalized[c] for c in candidates if c in normalized]
        if len(matches) > 1:
            raise InputError(
                f"Ambiguous CSV columns for {field}: {', '.join(matches)!r}."
            )
        resolved[field] = matches[0] if matches else None

    missing = [field for field in ("date", "nail_id", "length_mm") if not resolved[field]]
    if missing:
        raise InputError(
            "CSV is missing required column(s): " + ", ".join(missing) + "."
        )
    if not resolved["nail_type"]:
        warnings.append("Column 'nail_type' not found; assuming 'finger'.")
    if not resolved["method"]:
        warnings.append("Column 'method' not found; assuming 'edge'.")
    return resolved, warnings


def load_measurements(path: Union[str, Path]) -> LoadResult:
    """Load and validate a measurements CSV file.

    Required columns: date, nail_id, length_mm.
    Optional columns: nail_type, method, trimmed, note.
    """

    csv_path = Path(path)
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise InputError("CSV file is empty or has no header row.")
        resolved, warnings = _resolve_columns(reader.fieldnames)

        measurements: List[Measurement] = []
        seen: Dict[Tuple[str, date], int] = {}
        for row_number, row in enumerate(reader, start=2):
            if not any(
                (value or "").strip()
                for key, value in row.items()
                if key is not None and isinstance(value, str)
            ):
                continue

            raw_date = row.get(resolved["date"]) or ""
            raw_nail_id = (row.get(resolved["nail_id"]) or "").strip()
            raw_length = (row.get(resolved["length_mm"]) or "").strip()

            if not raw_nail_id:
                raise InputError(f"Row {row_number}: nail_id is empty.")
            if not raw_length:
                raise InputError(f"Row {row_number}: length_mm is empty.")
            try:
                length_mm = float(raw_length)
            except ValueError:
                raise InputError(
                    f"Row {row_number}: invalid length_mm {raw_length!r}."
                ) from None
            if not math.isfinite(length_mm) or length_mm < 0:
                raise InputError(
                    f"Row {row_number}: length_mm must be a finite non-negative number."
                )

            parsed_date = _parse_date(raw_date, row_number)
            key = (raw_nail_id, parsed_date)
            if key in seen:
                raise InputError(
                    f"Row {row_number}: duplicate measurement for {raw_nail_id!r} "
                    f"on {parsed_date}; first seen on row {seen[key]}."
                )
            seen[key] = row_number

            raw_type = (row.get(resolved["nail_type"]) or "").strip().casefold() if resolved["nail_type"] else ""
            nail_type = NAIL_TYPE_ALIASES.get(raw_type, raw_type) if raw_type else FINGER
            if nail_type not in VALID_NAIL_TYPES:
                raise InputError(
                    f"Row {row_number}: invalid nail_type {raw_type!r}; use finger or toe."
                )

            raw_method = (row.get(resolved["method"]) or "").strip().casefold() if resolved["method"] else ""
            method = METHOD_ALIASES.get(raw_method, raw_method) if raw_method else EDGE
            if method not in VALID_METHODS:
                raise InputError(
                    f"Row {row_number}: invalid method {raw_method!r}; use edge or mark."
                )

            raw_trimmed = (row.get(resolved["trimmed"]) or "") if resolved["trimmed"] else ""
            trimmed = _parse_bool(raw_trimmed, row_number)
            note = ((row.get(resolved["note"]) or "") if resolved["note"] else "").strip()

            measurements.append(
                Measurement(
                    date=parsed_date,
                    nail_id=raw_nail_id,
                    length_mm=length_mm,
                    nail_type=nail_type,
                    method=method,
                    trimmed=trimmed,
                    note=note,
                )
            )

    if not measurements:
        raise InputError("CSV has no data rows.")
    measurements.sort(key=lambda item: (item.nail_id, item.date))
    return LoadResult(measurements=tuple(measurements), warnings=tuple(warnings))


def _linear_fit(points: Sequence[Measurement]) -> Tuple[float, float]:
    """Return (slope in mm/day, R-squared) for a series with unique dates."""

    start = points[0].date
    xs = [float((point.date - start).days) for point in points]
    ys = [point.length_mm for point in points]
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    sxx = sum((x - mean_x) ** 2 for x in xs)
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    if sxx == 0:
        raise InputError("At least two different dates are required for a trend.")
    slope = sxy / sxx
    intercept = mean_y - slope * mean_x
    ss_tot = sum((y - mean_y) ** 2 for y in ys)
    ss_res = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys))
    if ss_tot == 0:
        r_squared = 1.0
    else:
        r_squared = max(0.0, min(1.0, 1.0 - ss_res / ss_tot))
    return slope, r_squared


def _analyze_series(nail_id: str, points: Sequence[Measurement]) -> NailAnalysis:
    points = sorted(points, key=lambda item: item.date)
    nail_type = points[0].nail_type
    method = points[0].method

    for point in points:
        if point.nail_type != nail_type:
            raise InputError(
                f"Nail {nail_id!r} mixes nail_type {nail_type!r} and {point.nail_type!r}."
            )
        if point.method != method:
            raise InputError(
                f"Nail {nail_id!r} mixes methods {method!r} and {point.method!r}; "
                "use one measurement method per series."
            )

    warnings: List[str] = []
    if len(points) < 2:
        return NailAnalysis(
            nail_id=nail_id,
            nail_type=nail_type,
            method=method,
            updates=tuple(points),
            intervals=(),
            segments=(),
            span_days=0,
            valid_days=0,
            growth_mm=0.0,
            average_rate_mm_per_day=None,
            rate_mm_per_day=None,
            rate_mm_per_week=None,
            rate_mm_per_month=None,
            r_squared=None,
            quality="insufficient",
            warnings=("Only one measurement; add another dated photo.",),
            reference_mm_per_month=REFERENCE_MM_PER_MONTH[nail_type],
        )

    intervals: List[Interval] = []
    segments: List[Segment] = []
    current_segment: List[Measurement] = [points[0]]
    excluded_count = 0

    for previous, current in zip(points, points[1:]):
        days = (current.date - previous.date).days
        growth = current.length_mm - previous.length_mm
        included = True
        reason = ""

        if current.trimmed and method == EDGE:
            included = False
            reason = "marked as trimmed"
        elif growth < -NEGATIVE_TOLERANCE_MM:
            included = False
            reason = (
                f"length decreased by {abs(growth):.2f} mm "
                "(trim, break, or measurement error)"
            )

        intervals.append(
            Interval(
                start_date=previous.date,
                end_date=current.date,
                days=days,
                start_mm=previous.length_mm,
                end_mm=current.length_mm,
                growth_mm=growth,
                rate_mm_per_day=growth / days,
                included=included,
                reason=reason,
            )
        )

        if included:
            current_segment.append(current)
        else:
            excluded_count += 1
            warnings.append(
                f"Excluded {previous.date.isoformat()} to {current.date.isoformat()}: {reason}."
            )
            if len(current_segment) > 1:
                segments.append(_make_segment(current_segment))
            current_segment = [current]

    if len(current_segment) > 1:
        segments.append(_make_segment(current_segment))

    valid_segments = segments
    if not valid_segments:
        warnings.append("No valid interval remained after excluding resets.")
        return NailAnalysis(
            nail_id=nail_id,
            nail_type=nail_type,
            method=method,
            updates=tuple(points),
            intervals=tuple(intervals),
            segments=(),
            span_days=(points[-1].date - points[0].date).days,
            valid_days=0,
            growth_mm=0.0,
            average_rate_mm_per_day=None,
            rate_mm_per_day=None,
            rate_mm_per_week=None,
            rate_mm_per_month=None,
            r_squared=None,
            quality="insufficient",
            warnings=tuple(warnings),
            reference_mm_per_month=REFERENCE_MM_PER_MONTH[nail_type],
        )

    valid_days = sum(segment.days for segment in valid_segments)
    growth_mm = sum(segment.growth_mm for segment in valid_segments)
    valid_points = sum(segment.points for segment in valid_segments)
    average_rate = growth_mm / valid_days if valid_days else None

    if len(valid_segments) == 1:
        rate = valid_segments[0].slope_mm_per_day
        r_squared: Optional[float] = valid_segments[0].r_squared
    else:
        rate = sum(
            segment.slope_mm_per_day * segment.days for segment in valid_segments
        ) / valid_days
        r_squared = None
        warnings.append(
            f"Rate is a duration-weighted average across {len(valid_segments)} "
            "segments after resets."
        )

    if valid_points == 2:
        warnings.append(
            "Only two measurements in the fitted segment; this is a single-interval estimate."
        )
    if valid_days < 14:
        warnings.append(
            "Valid tracking span is under 14 days; treat the rate as preliminary."
        )
    if r_squared is not None and valid_points >= 3 and r_squared < 0.9:
        warnings.append(
            f"R2 = {r_squared:.2f}; photo noise or non-constant growth may be present."
        )

    if (
        len(valid_segments) == 1
        and valid_points >= 4
        and valid_days >= 28
        and (r_squared is None or r_squared >= 0.9)
        and excluded_count == 0
    ):
        quality = "good"
    elif valid_points >= 3 and valid_days >= 14:
        quality = "fair"
    else:
        quality = "preliminary"

    return NailAnalysis(
        nail_id=nail_id,
        nail_type=nail_type,
        method=method,
        updates=tuple(points),
        intervals=tuple(intervals),
        segments=tuple(valid_segments),
        span_days=(points[-1].date - points[0].date).days,
        valid_days=valid_days,
        growth_mm=growth_mm,
        average_rate_mm_per_day=average_rate,
        rate_mm_per_day=rate,
        rate_mm_per_week=rate * 7.0,
        rate_mm_per_month=rate * DAYS_PER_MONTH,
        r_squared=r_squared,
        quality=quality,
        warnings=tuple(warnings),
        reference_mm_per_month=REFERENCE_MM_PER_MONTH[nail_type],
    )


def _make_segment(points: Sequence[Measurement]) -> Segment:
    slope, r_squared = _linear_fit(points)
    return Segment(
        start_date=points[0].date,
        end_date=points[-1].date,
        days=(points[-1].date - points[0].date).days,
        growth_mm=points[-1].length_mm - points[0].length_mm,
        slope_mm_per_day=slope,
        r_squared=r_squared,
        points=len(points),
    )


def analyze_measurements(
    measurements: Iterable[Measurement],
    nails: Optional[Sequence[str]] = None,
) -> List[NailAnalysis]:
    """Analyze measurements grouped by nail_id."""

    grouped: Dict[str, List[Measurement]] = defaultdict(list)
    for measurement in measurements:
        grouped[measurement.nail_id].append(measurement)

    selected = set(nails or [])
    unknown = sorted(selected - set(grouped))
    if unknown:
        raise InputError(
            "No measurements found for nail_id: " + ", ".join(repr(name) for name in unknown)
        )
    if selected:
        grouped = {key: value for key, value in grouped.items() if key in selected}
    if not grouped:
        raise InputError("No measurements to analyze.")

    return [
        _analyze_series(nail_id, grouped[nail_id])
        for nail_id in sorted(grouped)
    ]


def calibrate(
    reference_mm: float,
    reference_pixels: float,
    nail_pixels: Optional[float] = None,
    growth_pixels: Optional[float] = None,
) -> Calibration:
    """Convert pixel lengths to millimetres using a known reference length."""

    if not math.isfinite(reference_mm) or reference_mm <= 0:
        raise InputError("reference_mm must be a positive number.")
    if not math.isfinite(reference_pixels) or reference_pixels <= 0:
        raise InputError("reference_pixels must be a positive number.")
    if nail_pixels is not None and (
        not math.isfinite(nail_pixels) or nail_pixels < 0
    ):
        raise InputError("nail_pixels must be a non-negative number.")
    if growth_pixels is not None and (
        not math.isfinite(growth_pixels) or growth_pixels < 0
    ):
        raise InputError("growth_pixels must be a non-negative number.")

    mm_per_pixel = reference_mm / reference_pixels
    return Calibration(
        reference_mm=reference_mm,
        reference_pixels=reference_pixels,
        mm_per_pixel=mm_per_pixel,
        pixels_per_mm=1.0 / mm_per_pixel,
        nail_pixels=nail_pixels,
        nail_length_mm=nail_pixels * mm_per_pixel if nail_pixels is not None else None,
        growth_pixels=growth_pixels,
        growth_mm=growth_pixels * mm_per_pixel if growth_pixels is not None else None,
    )
