"""Public climate and energy data source fetchers."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any


USER_AGENT = "open-climate-verify/0.2.0 (+https://github.com/TheMoonlightLabs/open-climate-verify)"


@dataclass
class ProvenanceRecord:
    source: str
    url: str
    fetched_at: str
    sha256: str
    record_count: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _http_get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch_world_bank_indicator(
    country_iso3: str = "USA",
    indicator: str = "EN.GHG.CO2.PC.CE.AR5",
    start_year: int = 2015,
    end_year: int = 2022,
    timeout: int = 20,
) -> tuple[dict[int, float], ProvenanceRecord]:
    """Fetch annual indicator values from the World Bank v2 API."""
    url = (
        f"https://api.worldbank.org/v2/country/{country_iso3}/indicator/{indicator}"
        f"?date={start_year}:{end_year}&format=json&per_page=100"
    )
    raw = _http_get(url, timeout=timeout)
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, list) or len(payload) < 2 or not isinstance(payload[1], list):
        raise ValueError(f"Unexpected World Bank response for {country_iso3}/{indicator}")

    values: dict[int, float] = {}
    for row in payload[1]:
        val = row.get("value")
        year_str = row.get("date")
        if val is not None and year_str is not None:
            values[int(year_str)] = float(val)

    prov = ProvenanceRecord(
        source="world_bank",
        url=url,
        fetched_at=datetime.now(timezone.utc).isoformat(),
        sha256=sha256_bytes(raw),
        record_count=len(values),
    )
    return values, prov


def fetch_open_meteo_annual_temp(
    latitude: float = 40.7128,
    longitude: float = -74.0060,
    start_year: int = 2018,
    end_year: int = 2022,
    timeout: int = 20,
) -> tuple[dict[int, float], ProvenanceRecord]:
    """Fetch daily mean temperature from Open-Meteo Archive and aggregate to annual means."""
    url = (
        "https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={latitude}&longitude={longitude}"
        f"&start_date={start_year}-01-01&end_date={end_year}-12-31"
        "&daily=temperature_2m_mean&timezone=UTC"
    )
    raw = _http_get(url, timeout=timeout)
    payload = json.loads(raw.decode("utf-8"))
    daily = payload.get("daily", {})
    dates = daily.get("time", [])
    temps = daily.get("temperature_2m_mean", [])
    if not dates or len(dates) != len(temps):
        raise ValueError("Unexpected Open-Meteo archive response")

    buckets: dict[int, list[float]] = {}
    for d, t in zip(dates, temps):
        if t is not None:
            yr = int(d[:4])
            buckets.setdefault(yr, []).append(float(t))

    annual = {yr: round(sum(vals) / len(vals), 4) for yr, vals in sorted(buckets.items()) if vals}
    prov = ProvenanceRecord(
        source="open_meteo",
        url=url,
        fetched_at=datetime.now(timezone.utc).isoformat(),
        sha256=sha256_bytes(raw),
        record_count=len(annual),
    )
    return annual, prov


def fetch_owid_co2_per_capita(
    country_iso3: str = "USA",
    start_year: int = 2015,
    end_year: int = 2022,
    timeout: int = 30,
) -> tuple[dict[int, float], ProvenanceRecord]:
    """Fetch CO2 per capita from Our World in Data's public GitHub CSV."""
    url = "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-data.csv"
    raw = _http_get(url, timeout=timeout)
    text = raw.decode("utf-8")
    reader = csv.DictReader(io.StringIO(text))

    values: dict[int, float] = {}
    for row in reader:
        if row.get("iso_code") == country_iso3:
            yr_str = row.get("year")
            val_str = row.get("co2_per_capita")
            if yr_str and val_str:
                yr = int(yr_str)
                if start_year <= yr <= end_year:
                    values[yr] = float(val_str)

    prov = ProvenanceRecord(
        source="owid",
        url=url,
        fetched_at=datetime.now(timezone.utc).isoformat(),
        sha256=sha256_bytes(raw),
        record_count=len(values),
    )
    return values, prov


def fetch_owid_renewables_share(
    country_iso3: str = "DEU",
    start_year: int = 2018,
    end_year: int = 2022,
    timeout: int = 30,
) -> tuple[dict[int, float], ProvenanceRecord]:
    """Fetch renewable electricity share (% of electricity) from OWID's public GitHub CSV."""
    url = "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv"
    raw = _http_get(url, timeout=timeout)
    text = raw.decode("utf-8")
    reader = csv.DictReader(io.StringIO(text))

    values: dict[int, float] = {}
    for row in reader:
        if row.get("iso_code") == country_iso3:
            yr_str = row.get("year")
            val_str = row.get("renewables_share_elec")
            if yr_str and val_str:
                yr = int(yr_str)
                if start_year <= yr <= end_year:
                    values[yr] = float(val_str)

    prov = ProvenanceRecord(
        source="owid_energy",
        url=url,
        fetched_at=datetime.now(timezone.utc).isoformat(),
        sha256=sha256_bytes(raw),
        record_count=len(values),
    )
    return values, prov
