---
name: nail-growth-monitor
description: Monitor fingernail or toenail growth speed from periodic photos. Use when the user sends nail photos taken on different dates and asks how fast a nail is growing, wants to start a nail-growth log, or wants a progress check. Guides photo quality checks, scale calibration, measurement logging, and rate calculation with a small offline CLI.
---

# Nail Growth Monitor

Use this skill whenever the user provides nail photos for growth tracking. Resolve paths in this file against the directory containing this `SKILL.md`.

The CLI is Python 3.9+ and uses only the standard library. It runs offline; nail photos stay local unless the user explicitly shares them with another service.

## Workflow

1. **Inspect the photos before calculating anything.**
   - You need at least two dated photos of the same nail.
   - Confirm the same finger or toe, both the cuticle and free edge visible, sharp focus, consistent lighting, and a camera roughly perpendicular to the nail.
   - Look for a scale reference in the same plane as the nail: a metric ruler or a coin of known diameter. Without one, you can compare relative change only; do not invent millimetres.
   - If a photo is unusable, ask for a retake and say exactly what is missing. If the user has only one photo, record a baseline and ask for the next photo in 7-14 days.

2. **Choose one measurement method for the nail.**
   - `edge`: visible nail length from cuticle to free edge. Simple, but affected by trimming, filing, or breakage. The nail should stay untrimmed during the tracking window.
   - `mark`: put a tiny dot of nail polish on the nail plate near the cuticle at baseline and measure cuticle-to-dot distance. More robust when the user trims the free edge. Best for accurate tracking.
   - Do not mix methods in one nail series. If the user changes method, start a new series.
   - For detailed capture and measuring guidance, read [references/photo-protocol.md](references/photo-protocol.md).

3. **Measure and calibrate.**
   - Get the reference length in pixels, or read the millimetre ruler directly in the photo. To convert pixel measurements:

     ```text
     python "<skill_dir>/scripts/nail_growth.py" calibrate \
       --reference-mm 20 --reference-pixels 400 \
       --nail-pixels 240 --growth-pixels 40 --format json
     ```

   - Record millimetres, not pixels, in the log. A typical photo reading is only accurate to about +/-0.3-0.5 mm; do not present more precision than that.
   - Keep one CSV per user. Required columns are `date`, `nail_id`, and `length_mm`; the full recommended header is:

     ```csv
     date,nail_id,nail_type,length_mm,method,trimmed,note
     ```

     - `date` is ISO `YYYY-MM-DD`.
     - `nail_id` is a stable label such as `left-thumb` or `right-big-toe`.
     - `nail_type` is `finger` or `toe`.
     - `length_mm` is the measured edge length or cuticle-to-mark distance.
     - `trimmed` is `true` when the free edge was shortened before that photo; this only applies to the `edge` method.
     - Use `note` for breaks, mark changes, or photo problems.

4. **Run the calculation.**

   ```text
   python "<skill_dir>/scripts/nail_growth.py" analyze measurements.csv --format json
   ```

   Use `--format markdown` for a readable report or `--nail left-thumb` to isolate one nail. The CLI validates the CSV, excludes intervals marked as trimmed (or large unexplained decreases), fits separate segments after resets, and reports mm/day, mm/week, mm/month, R2, a quality label, and warnings.

   If Python is unavailable, use the same arithmetic manually: for each continuous segment, divide `(end_mm - first_mm)` by its day span, then average segments weighted by their days. Never compute one slope across a trim/reset.

5. **Reply briefly with the estimate and its limits.**
   - State the number of photos and the date range, then the estimated rate, for example: "Over 4 photos across 28 days, your left thumbnail grew about 0.114 mm/day (~3.48 mm/month). Fit quality is good; this is an estimate, not a medical measurement."
   - Mention any excluded trim/reset intervals, an R2 below 0.9, or a tracking span under 14 days (treat those as preliminary).
   - Reference averages for context only (healthy young adults; Yaemsiri et al., 2010): fingernails average about 3.47 mm/month and toenails about 1.62 mm/month. Individual variation is large. Do not label a result "normal" or "abnormal", and do not diagnose. If a rate looks surprising, verify calibration, nail identity, and trimming first; suggest a clinician if the user is concerned.
   - For an ongoing log, tell the user when to take the next photo (usually 7-14 days later) and to keep the same lighting, reference object, and method.

## Guardrails

- Never estimate absolute speed from one photo. Two photos give only a single interval.
- Do not continue a series if the photos show different nails or a different camera angle severe enough to change scale; ask for a consistent retake.
- If the file has no `nail_type` or `method` column, the CLI assumes `finger` and `edge` and emits a data note. Confirm that assumption with the user before relying on the result.
- Real nail photos and measurements are personal health data. Keep the log in the user's private workspace; do not upload it to a public repo or issue. Use the synthetic example data for demos.
- This skill is a measurement aid, not a medical device or medical advice.

## Files

- `scripts/nail_growth.py` - runnable CLI, no installation required
- `references/photo-protocol.md` - capture, calibration, and measuring checklist
- `examples/measurements.csv` - synthetic example log
