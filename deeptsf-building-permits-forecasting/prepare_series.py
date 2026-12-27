# Copyright 2026 INSIGHTSAI A.E.
# Licensed under the Apache License, Version 2.0. See the LICENSE file.
"""Turns building-permit decisions into weekly regional series in DeepTSF long format.

Input : CSV with the columns issue_date, decision_type, postal_code (one row per decision).
Output: CSV with the columns Index, Datetime, ID, Timeseries ID, Value (UTF-8 without BOM).

Usage:
    python prepare_series.py decisions.csv series.csv
    python prepare_series.py decisions.csv series.csv --start 2019-01-07 --end 2026-10-12

Requires: pandas
"""
import argparse

import pandas as pd

OA_PREFIXES = ("Οικοδομική Άδεια", "Οικοδομική άδεια")
EEDMK_PREFIXES = ("Έγκριση Εργασιών Δόμησης Μικρής Κλίμακας",)


def kind_of(decision_type):
    """OA = building permit, EEDMK = small-scale building works approval, None = not counted."""
    text = str(decision_type).strip()
    if text.startswith(OA_PREFIXES):
        return "OA"
    if text.startswith(EEDMK_PREFIXES):
        return "EEDMK"
    return None


def build_series(decisions, start, end, min_decisions):
    d = decisions.copy()
    d["issue_date"] = pd.to_datetime(d["issue_date"])
    d["kind"] = d["decision_type"].map(kind_of)
    d = d[d["kind"].notna()]

    # A week starts on Monday and is named after that Monday.
    day = d["issue_date"].dt.normalize()
    d["week"] = day - pd.to_timedelta(day.dt.weekday, unit="D")
    weeks = pd.date_range(start, end, freq="7D")
    d = d[d["week"].isin(weeks)]

    # Region = first two digits of the postal code (10-89). Anything else has no region.
    postal_code = d["postal_code"].astype("string").str.strip()
    d["region"] = postal_code.str.extract(r"^([1-8][0-9])", expand=False)

    result = {}
    for kind, rows in d.groupby("kind"):
        total = rows.groupby("week").size().reindex(weeks, fill_value=0)
        rest = total.copy()
        for region, group in rows.dropna(subset=["region"]).groupby("region"):
            if len(group) < min_decisions:
                continue
            series = group.groupby("week").size().reindex(weeks, fill_value=0)
            result[f"{kind}_{region}"] = series
            rest = rest - series
        # The remainder keeps the sum of all series equal to the national total.
        result[f"{kind}_REST"] = rest
    return result


def to_long_format(series):
    frames = [
        pd.DataFrame({"Datetime": s.index.strftime("%Y-%m-%d"), "ID": name,
                      "Timeseries ID": name, "Value": s.values})
        for name, s in sorted(series.items())
    ]
    long = pd.concat(frames, ignore_index=True)
    long.insert(0, "Index", range(len(long)))
    return long


def main():
    p = argparse.ArgumentParser(description="Weekly building-permit series for DeepTSF")
    p.add_argument("decisions")
    p.add_argument("output")
    p.add_argument("--start", default="2019-01-07", help="first Monday")
    p.add_argument("--end", default="2026-10-12", help="last Monday")
    p.add_argument("--min-decisions", type=int, default=2000,
                   help="a region gets its own series from this number of decisions")
    a = p.parse_args()

    if pd.Timestamp(a.start).weekday() != 0 or pd.Timestamp(a.end).weekday() != 0:
        p.error("--start and --end must be Mondays")

    decisions = pd.read_csv(a.decisions, dtype={"postal_code": "string"}, encoding="utf-8-sig")
    series = build_series(decisions, a.start, a.end, a.min_decisions)
    if not series:
        p.error("no building permits or small-scale approvals found in the input")
    long = to_long_format(series)
    long.to_csv(a.output, index=False, encoding="utf-8", lineterminator="\n")
    print(f"{len(series)} series, {len(long)} rows -> {a.output}")


if __name__ == "__main__":
    main()
