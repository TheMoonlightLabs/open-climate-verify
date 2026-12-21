"""Cross-source verification and discrepancy reporting."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

from .sources import ProvenanceRecord


@dataclass
class YearComparison:
    year: int
    source_a_value: float
    source_b_value: float
    abs_diff: float
    rel_diff_pct: float
    within_tolerance: bool


@dataclass
class VerificationReport:
    metric: str
    entity: str
    source_a: str
    source_b: str
    tolerance_pct: float
    overlap_years: int
    max_rel_diff_pct: float
    mean_rel_diff_pct: float
    passed: bool
    comparisons: list[YearComparison]
    provenance: list[ProvenanceRecord]

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric": self.metric,
            "entity": self.entity,
            "source_a": self.source_a,
            "source_b": self.source_b,
            "tolerance_pct": self.tolerance_pct,
            "overlap_years": self.overlap_years,
            "max_rel_diff_pct": self.max_rel_diff_pct,
            "mean_rel_diff_pct": self.mean_rel_diff_pct,
            "passed": self.passed,
            "comparisons": [asdict(c) for c in self.comparisons],
            "provenance": [p.to_dict() for p in self.provenance],
        }


def cross_verify_series(
    series_a: dict[int, float],
    series_b: dict[int, float],
    source_a_name: str,
    source_b_name: str,
    metric: str,
    entity: str,
    tolerance_pct: float = 5.0,
    provenance: list[ProvenanceRecord] | None = None,
) -> VerificationReport:
    """Compare two annual numeric series over their overlapping years."""
    common_years = sorted(set(series_a.keys()) & set(series_b.keys()))
    if not common_years:
        raise ValueError(f"No overlapping years between {source_a_name} and {source_b_name}")

    comparisons: list[YearComparison] = []
    for yr in common_years:
        va = series_a[yr]
        vb = series_b[yr]
        abs_diff = abs(va - vb)
        denom = max(abs(va), abs(vb), 1e-12)
        rel_diff_pct = (abs_diff / denom) * 100.0
        comparisons.append(
            YearComparison(
                year=yr,
                source_a_value=round(va, 6),
                source_b_value=round(vb, 6),
                abs_diff=round(abs_diff, 6),
                rel_diff_pct=round(rel_diff_pct, 4),
                within_tolerance=rel_diff_pct <= tolerance_pct,
            )
        )

    max_rel = max(c.rel_diff_pct for c in comparisons)
    mean_rel = sum(c.rel_diff_pct for c in comparisons) / len(comparisons)
    passed = all(c.within_tolerance for c in comparisons)

    return VerificationReport(
        metric=metric,
        entity=entity,
        source_a=source_a_name,
        source_b=source_b_name,
        tolerance_pct=tolerance_pct,
        overlap_years=len(comparisons),
        max_rel_diff_pct=round(max_rel, 4),
        mean_rel_diff_pct=round(mean_rel, 4),
        passed=passed,
        comparisons=comparisons,
        provenance=provenance or [],
    )


def compute_temp_anomaly(
    annual_temps: dict[int, float],
    baseline_start: int,
    baseline_end: int,
    provenance: list[ProvenanceRecord] | None = None,
) -> dict[str, Any]:
    """Compute annual temperature anomalies (C) relative to a baseline window."""
    baseline_vals = [
        temp for yr, temp in annual_temps.items() if baseline_start <= yr <= baseline_end
    ]
    if not baseline_vals:
        raise ValueError(
            f"No temperature records found in baseline window {baseline_start}-{baseline_end}"
        )

    baseline_mean = sum(baseline_vals) / len(baseline_vals)
    anomalies = {
        yr: round(temp - baseline_mean, 4)
        for yr, temp in sorted(annual_temps.items())
    }
    max_yr = max(anomalies, key=lambda y: anomalies[y])

    return {
        "baseline_start": baseline_start,
        "baseline_end": baseline_end,
        "baseline_years_count": len(baseline_vals),
        "baseline_mean_c": round(baseline_mean, 4),
        "max_anomaly_year": max_yr,
        "max_anomaly_c": anomalies[max_yr],
        "annual_anomalies_c": anomalies,
        "provenance": [p.to_dict() for p in (provenance or [])],
    }
