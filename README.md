# Drive Fleet Explorer

**[Open the live explorer](https://hazimali07.github.io/industrial-iot-databricks-lakehouse/)** · [Source quality and daily manifest](reports/quality.json) · [Build the aggregates](src/build_drive_study.py)

A reliability explorer for a full quarter of real drive telemetry. Compare reported failures with the amount of observed exposure, inspect daily readings for major models, and download exactly the model rows selected in the ledger.

| Q3 2025 observation | Value |
| --- | ---: |
| Accepted drive-days | 29,844,451 |
| Unique drive serials across the quarter | 332,915 |
| Source days included | 92 |
| Distinct models | 77 |
| Failure flags | 1,254 |
| Fleet annualized rate under these rules | 1.53% |

## From source files to the chart

1. Read every dated CSV from [Backblaze’s Q3 2025 archive](https://f001.backblazeb2.com/file/Backblaze-Hard-Drive-Data/data_Q3_2025.zip). The build decompresses one daily file at a time. It records file size, CRC, schema width, and counts for each partition.
2. Validate the date, drive serial, model, positive capacity, and binary failure flag. Collapse repeated rows with identical projected values, then quarantine conflicting rows that still share a serial on the same day.
3. Reconcile accepted, invalid, duplicate, and conflicting rows against the source count. All 92 days reconciled and all 29,844,451 source rows passed the selected-field acceptance checks.
4. Export only aggregates. The site receives full-fleet daily data, quarter totals for every model, and daily series for the 30 largest model cohorts. Unique serial counts are computed locally, with no serial values in the exported files.

The unit of exposure is one accepted drive record on one source date. Annualized failure rate is 365 times failure flags divided by accepted drive-days. The project uses its own inclusion rules and does not try to reproduce Backblaze’s filtered rankings. The rate describes this fleet and quarter. SMART 194 temperature coverage counts only plausible values between 1°C and 85°C and varies by model.

## Reproduce

```bash
python3 -m pip install -r requirements.txt
curl --fail --location --output data_Q3_2025.zip https://f001.backblazeb2.com/file/Backblaze-Hard-Drive-Data/data_Q3_2025.zip
python3 src/build_drive_study.py data_Q3_2025.zip
python3 -m unittest discover -s tests -v
python3 -m http.server 8000 --directory docs
```

The dataset download is approximately 1.1 GB. The measured archive SHA-256 is in the [quality report](reports/quality.json). The build and verification above use DuckDB.

## Databricks fixture

The original [environment check](00_environment_check.ipynb), [synthetic equipment generator](01_bronze_generate_telemetry.ipynb), and [Silver and Gold views](sql/02_silver_and_gold.sql) remain a separate Delta and Spark SQL exercise. That fixture uses generated events. The explorer uses only the real Backblaze archive.

Data by [Backblaze Drive Stats](https://www.backblaze.com/cloud-storage/resources/hard-drive-test-data). See Backblaze’s published data terms for reuse.
