# Photo and Measurement Protocol

Follow these notes when the user needs to take a new photo or is choosing a tracking method.

## What to photograph

- One nail at a time is easiest. The whole nail plate, cuticle, and free edge should be in frame.
- Keep the same finger or toe, hand or foot, and `nail_id` on every date.
- Take the photo in diffused light, with the camera perpendicular to the nail. Avoid hard shadows, flash glare, and strong perspective tilt.
- Keep the camera distance and zoom consistent. Fill a good part of the frame with the nail while leaving room for the scale reference.
- Take photos at about the same time of day. Natural nail growth is slow, so consistency matters more than the exact time.
- Remove hand cream or oil just before the photo if the nail surface is too shiny to read.

## Scale reference

- Put a metric ruler beside the nail, in the same plane, with millimetre marks readable.
- A coin with a known diameter works as an alternative, but confirm its actual diameter and record it. For example, a 1 yuan coin is about 25 mm, a US quarter is 24.26 mm, and a 1 euro coin is 23.25 mm. Do not assume a coin's size without checking.
- The reference and the nail must be at the same distance from the camera. A ruler held closer to the lens will give a wrong scale.
- When reading pixels, make the reference span as many pixels as reasonably possible. A longer reference (for example 20-30 mm on a ruler) reduces calibration error.
- If the user cannot include a reference, report relative change only (for example "about 8% longer" or "moved 12 pixels") and ask for a calibrated retake before giving mm/day.

## Edge method

1. Leave the nail untrimmed and unfiled during the tracking window.
2. At each photo, measure from the centre of the proximal nail fold (the cuticle line) to the centre of the free edge, along the nail's long axis.
3. Keep the measuring line in the same place from photo to photo. If the free edge is uneven, measure to the same visual point.
4. If the nail is trimmed, filed, or breaks, set `trimmed` to `true` on that row. The CLI excludes the reset interval and starts a new segment.

## Mark method

1. At baseline, use a toothpick or fine brush to place a tiny dot of nail polish on the nail plate, about 1-2 mm from the cuticle, centred across the nail.
2. Let it dry. Photograph the nail with the dot visible and the ruler in frame.
3. At each follow-up, measure from the cuticle line to the centre of the same dot along the nail axis. This distance increases as the nail grows.
4. The free edge may be trimmed without affecting the measurement. If the dot wears off, is covered, or is replaced, note it and start a new mark series.
5. The dot eventually reaches the free edge. For longer tracking, create a new baseline dot and begin a new series; do not splice the two series into one rate.

## Calibration

Use the CLI if you can express the measurements as pixels:

```text
python "<skill_dir>/scripts/nail_growth.py" calibrate \
  --reference-mm 20 --reference-pixels 400 \
  --nail-pixels 240 --growth-pixels 40 --format json
```

- `reference-mm` is the real length of the ruler span or coin diameter.
- `reference-pixels` is that same span measured in the image.
- `nail-pixels` is optional: the current cuticle-to-edge or cuticle-to-mark distance in pixels.
- `growth-pixels` is optional: a change between two photos in pixels.
- Write the resulting `nail_length_mm` into the measurements CSV.

If you can read the ruler directly, simply record the millimetre value. Either route is acceptable; the key is to use the same measuring points each time.

## Reading accuracy

- Expect roughly +/-0.3-0.5 mm of reading/calibration error on an ordinary phone photo.
- Very short intervals (a few days) magnify that error. A rate based on fewer than 14 days is preliminary.
- Four or more measurements across four or more weeks, a single continuous segment, and R2 of at least 0.9 give a much more trustworthy estimate.
- If the fitted trend looks non-linear or R2 is low, inspect the photos for inconsistent scale, focus, or trimming before trusting the number.

## Privacy

Nail photos can show skin, tattoos, jewellery, and background details. Keep them and the measurement log in a private location. Do not add a real photo or personal log to a public repository, issue, or demo. Use the synthetic example data that ships with this project instead.
