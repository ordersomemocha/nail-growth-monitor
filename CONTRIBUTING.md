# Contributing

Thanks for helping improve nail-growth-monitor.

## Ground rules

- Keep the tool offline and privacy-preserving. Do not add telemetry, photo uploads, or hidden network calls.
- Do not commit real nail photos, real measurement logs, or other personal health data. Use synthetic data for examples and tests.
- Keep the CLI's runtime dependencies at zero where possible. The current implementation uses only the Python standard library.
- This is a measurement aid, not a medical device. Avoid wording that diagnoses a condition or promises a "normal" result.

## Development setup

You need Python 3.9 or newer.

```bash
git clone https://github.com/ordersomemocha/nail-growth-monitor.git
cd nail-growth-monitor
python -m unittest discover -s tests -v
```

No install step is required for the tests or for `scripts/nail_growth.py`. If you want the console command too:

```bash
python -m pip install -e .
nail-growth --help
```

## Before opening a pull request

1. Add or update tests for any behavior change.
2. Run the complete suite:

   ```bash
   python -m unittest discover -s tests -v
   ```

3. Check the example still runs:

   ```bash
   python scripts/nail_growth.py analyze examples/measurements.csv
   ```

4. Regenerate `examples/sample-report.md` if the report format changed:

   ```bash
   python scripts/nail_growth.py analyze examples/measurements.csv --output examples/sample-report.md
   ```

5. Keep documentation in sync with behavior. If you change the CSV schema, update `SKILL.md`, `README.md`, `references/photo-protocol.md`, and the tests together.

## Commit style

Use short imperative subjects, for example:

- `fix: handle BOM in measurements CSV`
- `docs: clarify mark-method reset behavior`
- `test: cover duplicate dates`

Group related changes into a single commit. Keep unrelated refactors separate.

## Reporting issues

Use the issue templates. Include the command you ran, the Python version, and the relevant CSV header or a minimal synthetic CSV. Do **not** attach real nail photos or a real measurement log.

## License

By contributing, you agree that your contribution is licensed under the MIT License in this repository.
