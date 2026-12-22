"""Build aggregate-only evidence from Backblaze's Q3 2025 daily Drive Stats."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import tempfile
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile

import duckdb

START = date(2025, 7, 1)
END = date(2025, 9, 30)
SOURCE = "https://f001.backblazeb2.com/file/Backblaze-Hard-Drive-Data/data_Q3_2025.zip"
FIELDS = {"date", "serial_number", "model", "capacity_bytes", "failure"}
ROOT = Path(__file__).resolve().parents[1]


def daily_members(archive: ZipFile):
    result = {}
    for item in archive.infolist():
        leaf = Path(item.filename).name
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}\.csv", leaf) or "__MACOSX" in item.filename:
            continue
        day = date.fromisoformat(leaf[:10])
        if START <= day <= END:
            if day in result:
                raise ValueError(f"Duplicate source files for {day}")
            result[day] = item
    if not result:
        raise ValueError("The archive contains no dated CSV files for the selected quarter.")
    return sorted(result.items())


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def initialise(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS quarter_drives (serial VARCHAR PRIMARY KEY)")


def aggregate_day(conn, csv_path: Path, day: date, has_temp: bool):
    # SMART 194 is optional. Parse readings without treating implausible or absent data as zero.
    temperature = "TRY_CAST(smart_194_raw AS DOUBLE)" if has_temp else "NULL::DOUBLE"
    conn.execute(f"""
        CREATE OR REPLACE TEMP TABLE bronze AS
        SELECT TRY_CAST(date AS DATE) AS log_day, TRIM(serial_number) AS serial,
               TRIM(model) AS model, TRY_CAST(capacity_bytes AS BIGINT) AS capacity,
               TRY_CAST(failure AS INTEGER) AS failure, {temperature} AS temp
        FROM read_csv(?, header=true, delim=',', quote='"', all_varchar=true,
                      strict_mode=true, sample_size=2048)
    """, [str(csv_path)])
    raw = conn.execute("SELECT COUNT(*) FROM bronze").fetchone()[0]
    conn.execute("""
        CREATE OR REPLACE TEMP TABLE valid AS
        SELECT DISTINCT serial, model, capacity, failure,
               CASE WHEN isfinite(temp) AND temp BETWEEN 1 AND 85 THEN temp END AS temp
        FROM bronze
        WHERE log_day = ? AND COALESCE(serial,'') <> '' AND COALESCE(model,'') <> ''
            AND capacity > 0 AND failure IN (0,1)
    """, [day])
    bad = conn.execute("""
        SELECT COUNT(*) FROM bronze
        WHERE NOT COALESCE(log_day = ? AND COALESCE(serial,'') <> ''
            AND COALESCE(model,'') <> '' AND capacity > 0 AND failure IN (0,1), FALSE)
    """, [day]).fetchone()[0]
    distinct_n = conn.execute("SELECT COUNT(*) FROM valid").fetchone()[0]
    duplicates = raw - bad - distinct_n
    conn.execute("""
        CREATE OR REPLACE TEMP TABLE silver AS
        SELECT * FROM valid QUALIFY COUNT(*) OVER (PARTITION BY serial) = 1
    """)
    models = conn.execute("""
        SELECT model, COUNT(*) AS days, SUM(failure)::BIGINT AS failures,
               COUNT(temp) AS temperature_rows, COALESCE(SUM(temp),0) AS temperature_sum
        FROM silver GROUP BY model ORDER BY model
    """).fetchall()
    accepted = sum(row[1] for row in models)
    conflicts = distinct_n - accepted
    if min(bad, duplicates, conflicts) < 0 or raw != accepted + bad + duplicates + conflicts:
        raise ValueError(f"Day {day} failed row reconciliation")
    conn.execute("INSERT OR IGNORE INTO quarter_drives SELECT serial FROM silver")
    return {"raw": raw, "invalid": bad, "duplicates": duplicates, "conflicts": conflicts}, models


def export_results(zip_path: Path, output: Path):
    summary = Counter()
    per_model = defaultdict(lambda: [0, 0, 0, 0.0])
    model_series = defaultdict(list)
    days = []
    manifest = []
    with duckdb.connect(config={"threads": 4, "memory_limit": "2GB"}) as conn, ZipFile(zip_path) as archive, tempfile.TemporaryDirectory() as tempdir:
        initialise(conn)
        members = daily_members(archive)
        scratch = Path(tempdir) / "daily.csv"
        for day, item in members:
            with archive.open(item) as stream:
                header = next(csv.reader([stream.readline().decode("utf-8-sig")]))
                if not FIELDS <= set(header):
                    raise ValueError(f"{day} is missing required columns: {sorted(FIELDS-set(header))}")
            with archive.open(item) as stream, scratch.open("wb") as file:
                shutil.copyfileobj(stream, file, 1 << 20)
            quality, models = aggregate_day(conn, scratch, day, "smart_194_raw" in header)
            window = [0, 0, 0, 0.0]
            for name, *counts in models:
                model_series[name].append([len(days), *counts[:3], round(counts[3], 2)])
                for index, value in enumerate(counts):
                    window[index] += value
                    per_model[name][index] += value
            summary.update(quality)
            days.append([day.isoformat(), *window[:3], round(window[3], 2), quality["raw"]])
            manifest.append({"date": day.isoformat(), "member": item.filename,
                             "bytes": item.file_size, "crc32": f"{item.CRC:08x}",
                             "schemaColumns": len(header), **quality, "accepted": window[0]})
            if len(days) % 10 == 0:
                print(f"{len(days)}/{len(members)} files · {summary['raw']:,} source rows", flush=True)
        drive_count = conn.execute("SELECT COUNT(*) FROM quarter_drives").fetchone()[0]
    observed = {row[0] for row in days}
    missing = [(START + timedelta(days=i)).isoformat() for i in range((END-START).days+1)
               if (START + timedelta(days=i)).isoformat() not in observed]
    total = sum(d[1] for d in days)
    failures = sum(d[2] for d in days)
    if total != sum(model[0] for model in per_model.values()) or failures != sum(model[1] for model in per_model.values()):
        raise ValueError("Daily and by-model aggregates do not reconcile")
    models = sorted(per_model.items(), key=lambda item: (-item[1][0], item[0]))
    evidence = {
        "source": SOURCE, "start": START.isoformat(), "end": END.isoformat(),
        "archiveSha256": digest(zip_path), "files": len(days), "missingDays": missing,
        "quality": dict(summary), "driveDays": total, "failures": failures,
        "physicalSerials": drive_count, "temperatureRows": sum(d[3] for d in days),
        "modelCount": len(models),
    }
    public = {
        **evidence, "daily": days,
        "models": [[name, *counts[:3], round(counts[3], 2)] for name, counts in models],
        "series": {name: model_series[name] for name, _ in models[:30]},
    }
    (output / "docs/assets").mkdir(parents=True, exist_ok=True)
    (output / "reports").mkdir(parents=True, exist_ok=True)
    (output / "docs/assets/quarter.json").write_text(json.dumps(public, separators=(",", ":")) + "\n")
    (output / "reports/quality.json").write_text(json.dumps({**evidence, "dailyManifest": manifest}, indent=2) + "\n")
    print(json.dumps(evidence, indent=2), flush=True)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("archive", type=Path)
    args.add_argument("--output", type=Path, default=ROOT)
    values = args.parse_args()
    export_results(values.archive, values.output)


if __name__ == "__main__":
    main()
