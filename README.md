# nail-growth-monitor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A small **Agent Skill** plus an offline Python CLI for tracking fingernail and toenail growth from periodic photos.

You (or your agent) take a photo every week or two, measure the nail with a scale reference, and append one row to a CSV. The CLI turns that log into a growth rate in mm/day, mm/week, and mm/month, with quality checks for short tracking windows, trimming resets, and noisy readings.

> This is a measurement aid, not a medical device or medical advice. Nail growth varies widely between people and over time.

## What is in the box

- `SKILL.md`: instructions an agent follows when you send nail photos.
- `scripts/nail_growth.py`: runnable CLI; no installation needed for local use.
- `nail_growth/`: the Python package behind the CLI.
- `references/photo-protocol.md`: capture, calibration, and measuring checklist.
- `examples/measurements.csv`: synthetic example log.
- `tests/`: standard-library `unittest` suite.

The CLI uses **only the Python standard library** (Python 3.9+). It never uploads your photos or measurements.

## How it works

```text
periodic photo with a ruler/coin
            |
            v
calibrate pixels -> mm, or read the ruler
            |
            v
append one row per nail per photo to a CSV
            |
            v
nail_growth analyze -> rate + quality + warnings
```

Two measurement methods are supported:

| Method | What you measure | Best for | Watch out for |
| --- | --- | --- | --- |
| `edge` | Cuticle line to the centre of the free edge | Simple tracking when the nail stays untrimmed | Trimming, filing, or breakage reset the length |
| `mark` | Cuticle line to a tiny dot of nail polish placed near the cuticle at baseline | Accurate tracking even if you trim the free edge | The dot must stay visible and unchanged |

Use one method per nail. Detailed instructions are in [references/photo-protocol.md](references/photo-protocol.md).

## Install

### Use it as an Agent Skill

Clone the repository into your agent's skills directory. For DeepSeek Harness and other agents that read `~/.agents/skills`, use:

```bash
git clone https://github.com/ordersomemocha/nail-growth-monitor.git \
  ~/.agents/skills/nail-growth-monitor
```

PowerShell:

```powershell
git clone https://github.com/ordersomemocha/nail-growth-monitor.git "$HOME\.agents\skills\nail-growth-monitor"
```

If your agent uses a different skill directory, copy the whole folder there instead. The repository root is the skill folder because it contains `SKILL.md`.

Start a new chat so the skill catalog refreshes, then send the agent two or more dated nail photos. A suitable prompt:

> Use the nail-growth-monitor skill. Here are my baseline photo (2026-11-01) and today's photo (2026-11-29). The ruler is in frame. Please check the photos, measure the left thumbnail, update my CSV, and tell me the growth rate.

The agent handles the image reading and CSV update; the CLI does the arithmetic and quality checks. For the photo checklist the agent uses, open [SKILL.md](SKILL.md).

### Use it as a CLI only

Run it directly from a checkout:

```bash
python scripts/nail_growth.py --help
```

Or install the optional console command:

```bash
pip install -e .
nail-growth --help
```

`pip install -e .` requires `setuptools>=61`; the code itself has no third-party runtime dependencies.

## Quick start

1. **Take a photo** of the same nail each time, with a metric ruler beside it in the same plane. Use even lighting and keep the camera perpendicular to the nail.
2. **Choose `edge` or `mark`** and stay with it for that nail.
3. **Calibrate** if you are measuring in pixels:

   ```bash
   python scripts/nail_growth.py calibrate \
     --reference-mm 20 --reference-pixels 400 \
     --nail-pixels 240 --growth-pixels 40 --format json
   ```

   Example result: `mm_per_pixel = 0.05`, so a 240 px nail is `12.0 mm` and a 40 px change is `2.0 mm`.
4. **Write a CSV** like [examples/measurements.csv](examples/measurements.csv):

   ```csv
   date,nail_id,nail_type,length_mm,method,trimmed,note
   2026-11-01,left-thumb,finger,11.2,edge,false,baseline
   2026-11-08,left-thumb,finger,12.0,edge,false,
   2026-11-15,left-thumb,finger,12.8,edge,false,
   2026-11-22,left-thumb,finger,13.6,edge,false,
   2026-11-29,left-thumb,finger,14.4,edge,false,
   ```
5. **Analyze it**:

   ```bash
   python scripts/nail_growth.py analyze examples/measurements.csv
   ```

   ```text
   # Nail Growth Report

   ## left-thumb
   - Nail type: finger
   - Method: edge
   - Measurements: 5
   - Tracking span: 28 days (2026-11-01 -> 2026-11-29)
   - Valid tracking: 28 days, 3.20 mm measured growth
   - Estimated rate: 0.114 mm/day | 0.80 mm/week | 3.48 mm/month
   - Linear fit: R2 = 1.000
   - Quality: good
   ...
   ```

For a machine-readable result, add `--format json`. For one nail only, add `--nail left-thumb`. To save the report, add `--output report.md`.

## CSV format

Required columns are `date`, `nail_id`, and `length_mm`. The recommended full header:

```csv
date,nail_id,nail_type,length_mm,method,trimmed,note
```

| Column | Required | Description |
| --- | --- | --- |
| `date` | yes | ISO date, `YYYY-MM-DD`. Slash form `YYYY/MM/DD` is accepted too. |
| `nail_id` | yes | Stable label such as `left-thumb` or `right-big-toe`. |
| `nail_type` | no | `finger` (default) or `toe`. |
| `length_mm` | yes | Measured length in millimetres: edge length or cuticle-to-mark distance. |
| `method` | no | `edge` (default) or `mark`. Do not mix methods in one nail series. |
| `trimmed` | no | `true`/`false` (default `false`). Set `true` when the free edge was shortened before that photo. |
| `note` | no | Free text for a break, mark change, or photo problem. |

One row is one nail on one date. For example, five dates of two nails means ten rows. The CSV must be UTF-8 (a BOM from Excel is fine).

When the `nail_type` or `method` column is missing, the CLI assumes `finger` and `edge` and adds a data note to the report.

## How trimming and outliers are handled

For `edge` measurements, a lower length is usually a trim or break, not negative growth. The CLI:

- excludes an interval marked `trimmed=true`;
- also excludes any unexplained drop larger than 0.2 mm;
- starts a new linear segment at the reset point;
- reports a duration-weighted average if there is more than one valid segment;
- lists each excluded interval in the report.

For `mark` measurements, trimming the free edge does not affect the distance to the dot, so the trimmed flag does not break the series. An unexplained large drop is still excluded as a possible measurement error.

If an outlier makes a segment too short, the report says so and lowers its quality label. Fix the log and rerun; no data is deleted automatically.

## Calibrate command

```text
python scripts/nail_growth.py calibrate \
  --reference-mm 20 --reference-pixels 400 \
  [--nail-pixels 240] [--growth-pixels 40] \
  [--format markdown|json] [--output PATH]
```

- `--reference-mm`: real length of the ruler span or coin diameter.
- `--reference-pixels`: the same span in image pixels.
- `--nail-pixels`: optional current nail length in pixels.
- `--growth-pixels`: optional change between two photos in pixels.

The command prints the scale and, when provided, the converted nail length and growth.

## Reading the result

- **Rate**: `rate_mm_per_day` is the fitted slope for the valid tracking data; week and month values are that slope times 7 and 30.4375.
- **R2**: how well a straight line fits the measurements. Values near 1.0 mean consistent readings. With only two points R2 is not informative; quality stays preliminary/fair instead of good.
- **Quality**: `good` needs at least 4 points, at least 28 valid days, R2 >= 0.9, and no resets; `fair` needs at least 3 points and 14 valid days; shorter or noisier data is `preliminary`; fewer than two usable points is `insufficient`.
- **Reference averages** (healthy young adults): fingernails about **3.47 mm/month** and toenails about **1.62 mm/month** (Yaemsiri et al., 2010, [PubMed 19744178](https://pubmed.ncbi.nlm.nih.gov/19744178/)). These are context only. They are not a normal range and not a diagnosis.
- **Practical accuracy**: an ordinary phone photo is typically readable to about +/-0.3-0.5 mm. Rates from less than 14 days are preliminary. Keep the same scale reference, lighting, and measuring points.

If the result is far from the reference average, first check calibration, nail identity, trimming, and photo consistency. Do not try to diagnose a health condition from this tool.

## As an agent skill

The agent should:

1. Check the photos for same nail, dates, sharpness, and scale reference.
2. Decide edge vs mark and reject mixed methods.
3. Calibrate and record millimetres.
4. Append rows rather than rewriting history, and rerun `analyze`.
5. Reply with the number of photos, date span, estimated rate, quality, and caveats.
6. Keep real photos and logs private.

If the user has only one photo, the agent should set a baseline and ask for the next photo in 7-14 days. If there is no ruler or coin with a known size, the agent should report relative change only until a calibrated photo is available.

The full agent-facing instructions are in [SKILL.md](SKILL.md).

## Tests

```bash
python -m unittest discover -s tests -v
```

The suite uses only the standard library. It covers linear growth fits, trim/negative-change handling, mark-method behavior, CSV validation, calibration, JSON/Markdown output, error exit codes, and the `python -m nail_growth` entry point.

## Project layout

```text
nail-growth-monitor/
├── SKILL.md
├── README.md
├── LICENSE
├── CONTRIBUTING.md
├── pyproject.toml
├── nail_growth/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   └── core.py
├── scripts/
│   └── nail_growth.py
├── references/
│   └── photo-protocol.md
├── examples/
│   ├── measurements.csv
│   └── sample-report.md
├── tests/
│   ├── test_cli.py
│   └── test_core.py
└── .github/
    ├── ISSUE_TEMPLATE/
    └── workflows/
```

## Limitations

- The CLI does not perform automatic nail segmentation. The agent (or the user) reads the cuticle, edge, mark, and reference from the photo; the CLI converts and checks the numbers.
- Absolute accuracy depends on the scale reference being in the same plane as the nail.
- Artificial nails, gel polish covering the cuticle, severe nail disease, and very short tracking windows can make readings unreliable. Note these conditions in `note`.
- The tool estimates growth from the visible nail plate; it does not measure or diagnose medical conditions.

## License

MIT. See [LICENSE](LICENSE).

## 中文快速开始

这是一个给 Agent 用的“指甲生长监测”Skill，外加一个离线 Python 小工具。

1. 把整个仓库放到 Agent 的 skills 目录（DeepSeek Harness 可用 `~/.agents/skills/nail-growth-monitor`），然后新建一个会话。
2. 每次拍同一根指甲，旁边放一把毫米刻度尺，或一枚尺寸已知的硬币，确保尺子/硬币和指甲在同一个平面、光线一致。
3. 二选一：  
   - **边缘法（`edge`）**：量“甲根月牙线到指甲游离缘中点”的长度，期间不要修剪指甲；  
   - **标记法（`mark`）**：在甲根附近点一个小指甲油点，量“甲根到标记点”的距离，修剪游离缘不影响结果。
4. 用 Agent 读取照片并写入 `measurements.csv`，或自行用 CLI：

   ```bash
   python scripts/nail_growth.py analyze measurements.csv
   python scripts/nail_growth.py analyze measurements.csv --format json
   python scripts/nail_growth.py calibrate --reference-mm 20 --reference-pixels 400 --nail-pixels 240 --format json
   ```

5. 结果会给出 `毫米/天`、`毫米/周`、`毫米/月`、拟合度 R2、数据质量和警告。指甲平均生长速度的参考值（健康年轻人）约为手指甲 3.47 毫米/月、脚趾甲 1.62 毫米/月（Yaemsiri 等，2010），仅供对照，不是“正常范围”，也不是医疗诊断。
6. 真实指甲照片和测量记录属于个人健康数据，请只保存在本机，不要提交到公开仓库或公开 issue。

Agent 使用说明见 [SKILL.md](SKILL.md)，拍照与测量细节见 [references/photo-protocol.md](references/photo-protocol.md)。
