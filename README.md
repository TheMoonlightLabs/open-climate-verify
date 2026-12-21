# open-climate-verify

Reproducible cross-source verification CLI and Python library for public climate and energy datasets, with SHA-256 provenance tracking.

## Features

- **Cross-verify CO2 per capita** between the World Bank API (`EN.GHG.CO2.PC.CE.AR5`) and Our World in Data (`owid-co2-data.csv`).
- **Fetch historical temperature** from the Open-Meteo Archive API.
- **Compute annual temperature anomalies** against a multi-year baseline using Open-Meteo daily `temperature_2m_mean`.
- **SHA-256 provenance** recorded for every raw upstream response (`url`, `fetched_at`, `sha256`, `record_count`).
- **Zero third-party runtime dependencies** — uses Python standard library (`urllib`, `csv`, `json`, `hashlib`, `argparse`).

## Installation

```bash
pip install -e .
```

## CLI Usage

```bash
# Cross-verify USA CO2 per capita (2018-2021) within 5% tolerance
open-climate-verify verify-co2 --country USA --start 2018 --end 2021 --tolerance 5.0

# Fetch daily max temperature for Berlin
open-climate-verify fetch-temp --lat 52.52 --lon 13.41 --start 2024-01-01 --end 2024-01-07

# Compute NYC annual temperature anomaly (2015-2023) vs 2015-2019 baseline
open-climate-verify temp-anomaly --lat 40.71 --lon -74.01 --start 2015 --end 2023 --baseline-start 2015 --baseline-end 2019
```

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## License

MIT
