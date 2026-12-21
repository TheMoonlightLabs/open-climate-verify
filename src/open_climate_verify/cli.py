"""Command-line interface for open-climate-verify."""

from __future__ import annotations

import argparse
import json
import sys

from .sources import (
    fetch_open_meteo_annual_temp,
    fetch_owid_co2_per_capita,
    fetch_owid_energy_per_capita,
    fetch_owid_electricity_access,
    fetch_owid_renewables_share,
    fetch_world_bank_indicator,
)
from .verify import compute_temp_anomaly, cross_verify_series


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="open-climate-verify",
        description="Cross-verify public climate & energy datasets with SHA-256 provenance.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    co2 = sub.add_parser("verify-co2", help="Cross-verify CO2 per capita (World Bank vs OWID)")
    co2.add_argument("--country", default="USA", help="ISO3 country code (default: USA)")
    co2.add_argument("--start-year", type=int, default=2015)
    co2.add_argument("--end-year", type=int, default=2022)
    co2.add_argument("--tolerance-pct", type=float, default=5.0)
    co2.add_argument("--out", help="Optional JSON output file path")

    ren = sub.add_parser(
        "verify-renewables",
        help="Cross-verify renewable electricity share (World Bank EG.ELC.RNEW.ZS vs OWID)",
    )
    ren.add_argument("--country", default="DEU", help="ISO3 country code (default: DEU)")
    ren.add_argument("--start-year", type=int, default=2018)
    ren.add_argument("--end-year", type=int, default=2022)
    ren.add_argument("--tolerance-pct", type=float, default=5.0)
    ren.add_argument("--out", help="Optional JSON output file path")

    eng = sub.add_parser(
        "verify-energy",
        help="Cross-verify energy per capita (World Bank EG.USE.PCAP.KG.OE x11.63 kWh vs OWID)",
    )
    eng.add_argument("--country", default="USA", help="ISO3 country code (default: USA)")
    eng.add_argument("--start-year", type=int, default=2018)
    eng.add_argument("--end-year", type=int, default=2022)
    eng.add_argument("--tolerance-pct", type=float, default=5.0)
    eng.add_argument("--out", help="Optional JSON output file path")

    elec = sub.add_parser(
        "verify-electricity-access",
        help="Cross-verify electricity access (%%) between World Bank and OWID",
    )
    elec.add_argument("--country", default="IND", help="ISO3 country code (default: IND)")
    elec.add_argument("--start-year", type=int, default=2018)
    elec.add_argument("--end-year", type=int, default=2022)
    elec.add_argument("--tolerance", type=float, default=2.0, help="Max relative diff %% (default: 2.0)")
    elec.add_argument("--out", default=None, help="Optional output JSON file path")

    temp = sub.add_parser("fetch-temp", help="Fetch annual mean temperature from Open-Meteo")
    temp.add_argument("--lat", type=float, default=40.7128)
    temp.add_argument("--lon", type=float, default=-74.0060)
    temp.add_argument("--start-year", type=int, default=2018)
    temp.add_argument("--end-year", type=int, default=2022)

    anom = sub.add_parser(
        "temp-anomaly",
        help="Compute annual temperature anomaly vs a baseline window from Open-Meteo",
    )
    anom.add_argument("--lat", type=float, default=40.7128)
    anom.add_argument("--lon", type=float, default=-74.0060)
    anom.add_argument("--start-year", type=int, default=1991)
    anom.add_argument("--end-year", type=int, default=2023)
    anom.add_argument("--baseline-start", type=int, default=1991)
    anom.add_argument("--baseline-end", type=int, default=2020)
    anom.add_argument("--out", help="Optional JSON output file path")

    args = parser.parse_args(argv)

    if args.command == "verify-co2":
        wb_vals, wb_prov = fetch_world_bank_indicator(
            country_iso3=args.country,
            start_year=args.start_year,
            end_year=args.end_year,
        )
        owid_vals, owid_prov = fetch_owid_co2_per_capita(
            country_iso3=args.country,
            start_year=args.start_year,
            end_year=args.end_year,
        )
        report = cross_verify_series(
            wb_vals,
            owid_vals,
            source_a_name="world_bank",
            source_b_name="owid",
            metric="co2_per_capita",
            entity=args.country,
            tolerance_pct=args.tolerance_pct,
            provenance=[wb_prov, owid_prov],
        )
        report_dict = report.to_dict()
        report_dict["methodology_note"] = (
            "OWID uses the substitution method for primary energy (counting non-fossil electricity at "
            "thermal-equivalent input), whereas World Bank EG.USE.PCAP.KG.OE (IEA) uses physical energy "
            "content. Divergences of 5-8% (e.g. DEU ~7.74%) reflect accounting methodology rather than data error."
        )
        output = json.dumps(report_dict, indent=2)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(output + "\n")
        else:
            print(output)
        return 0 if report.passed else 2

    if args.command == "verify-renewables":
        wb_vals, wb_prov = fetch_world_bank_indicator(
            country_iso3=args.country,
            indicator="EG.ELC.RNEW.ZS",
            start_year=args.start_year,
            end_year=args.end_year,
        )
        owid_vals, owid_prov = fetch_owid_renewables_share(
            country_iso3=args.country,
            start_year=args.start_year,
            end_year=args.end_year,
        )
        report = cross_verify_series(
            wb_vals,
            owid_vals,
            source_a_name="world_bank",
            source_b_name="owid_energy",
            metric="renewables_share_elec_pct",
            entity=args.country,
            tolerance_pct=args.tolerance_pct,
            provenance=[wb_prov, owid_prov],
        )
        output = json.dumps(report.to_dict(), indent=2)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(output + "\n")
        else:
            print(output)
        return 0 if report.passed else 2

    if args.command == "verify-energy":
        wb_raw, wb_prov = fetch_world_bank_indicator(
            country_iso3=args.country,
            indicator="EG.USE.PCAP.KG.OE",
            start_year=args.start_year,
            end_year=args.end_year,
        )
        # Convert kg of oil equivalent to kWh (1 kgOE = 11.63 kWh)
        wb_vals = {yr: val * 11.63 for yr, val in wb_raw.items()}
        owid_vals, owid_prov = fetch_owid_energy_per_capita(
            country_iso3=args.country,
            start_year=args.start_year,
            end_year=args.end_year,
        )
        report = cross_verify_series(
            wb_vals,
            owid_vals,
            source_a_name="world_bank_eg_use_pcap_kg_oe_x11.63",
            source_b_name="owid_energy_per_capita_kwh",
            metric="energy_per_capita_kwh",
            entity=args.country,
            tolerance_pct=args.tolerance_pct,
            provenance=[wb_prov, owid_prov],
        )
        output = json.dumps(report.to_dict(), indent=2)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(output + "\n")
        else:
            print(output)
        return 0 if report.passed else 2

    if args.command == "fetch-temp":
        vals, prov = fetch_open_meteo_annual_temp(
            latitude=args.lat,
            longitude=args.lon,
            start_year=args.start_year,
            end_year=args.end_year,
        )
        print(json.dumps({"annual_temp_c": vals, "provenance": prov.to_dict()}, indent=2))
        return 0

    if args.command == "temp-anomaly":
        vals, prov = fetch_open_meteo_annual_temp(
            latitude=args.lat,
            longitude=args.lon,
            start_year=args.start_year,
            end_year=args.end_year,
        )
        report = compute_temp_anomaly(
            vals,
            baseline_start=args.baseline_start,
            baseline_end=args.baseline_end,
            provenance=[prov],
        )
        output = json.dumps(report.to_dict(), indent=2)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(output + "\n")
        else:
            print(output)
        return 0

    if args.command == "verify-electricity-access":
        wb_vals, wb_prov = fetch_world_bank_indicator(
            country_iso3=args.country,
            indicator="EG.ELC.ACCS.ZS",
            start_year=args.start_year,
            end_year=args.end_year,
        )
        owid_vals, owid_prov = fetch_owid_electricity_access(
            country_iso3=args.country,
            start_year=args.start_year,
            end_year=args.end_year,
        )
        report = cross_verify_series(
            wb_vals,
            owid_vals,
            source_a_name="world_bank",
            source_b_name="owid",
            metric="electricity_access_pct",
            entity=args.country,
            tolerance_pct=args.tolerance,
            provenance=[wb_prov, owid_prov],
        )
        output = json.dumps(report.to_dict(), indent=2)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(output + "\n")
        else:
            print(output)
        return 0 if report.passed else 2

    return 1


if __name__ == "__main__":
    sys.exit(main())
