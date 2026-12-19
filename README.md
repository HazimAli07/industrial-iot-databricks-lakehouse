# Industrial IoT Databricks Lakehouse

Databricks/PySpark portfolio project that generates synthetic equipment telemetry and writes it to Delta. The Silver SQL view labels invalid and duplicate events. The Gold view summarizes accepted telemetry by plant, equipment type and UTC hour.

## Problem

Industrial analytics starts with trustworthy event generation, consistent identifiers, timestamps, and a repeatable landing layer. The generator creates telemetry at a scale that can exercise quality checks and hourly aggregation. The quality view retains every Bronze row and assigns its first failing check.

## Tools

Databricks · PySpark · Delta Lake · Spark SQL · Python

## Verified implementation

| Evidence | Result |
| --- | ---: |
| Synthetic telemetry rows | 1,000,000 |
| Synthetic machines | 200 |
| Plants | 5 |
| Equipment types | Pump, Compressor, Motor, Turbine |
| Event cadence | One generated event per minute |
| Output format | Delta table |
| Output table | `workspace.industrial_iot.bronze_equipment_telemetry` |
| Source-system label | `synthetic_iot_gateway` |

The notebook uses fixed Spark random seeds and deterministic identifiers. Each row includes an `event_id`, `machine_id`, `plant_id`, `equipment_type`, UTC `event_timestamp`, air/process temperature, rotational speed, torque, tool wear, vibration, pressure, a simulator-derived `failure_flag`, `source_system`, and `ingested_at`.

## Failure-label rule

`failure_flag` is a transparent simulator label, not an observed maintenance outcome. A row is marked `1` when vibration exceeds 8.6 mm/s, process temperature exceeds 47 °C, or both tool wear exceeds 240 minutes and torque exceeds 72 Nm. The label is retained to support later quality and modelling work, but it must not be described as production failure performance.

## Run in Databricks

1. Import [`00_environment_check.ipynb`](00_environment_check.ipynb) and run all cells. It checks Spark, creates `workspace.industrial_iot` when permitted, and selects that schema.
2. Import [`01_bronze_generate_telemetry.ipynb`](01_bronze_generate_telemetry.ipynb) and run all cells.
3. The generator writes the Bronze Delta table with overwrite mode and asserts that exactly 1,000,000 rows were written.
4. Verify the result with:

```sql
SELECT COUNT(*) AS rows_written
FROM workspace.industrial_iot.bronze_equipment_telemetry;
```

## Review quality and the hourly summary

After the two notebooks complete, use the [Silver and Gold SQL script](sql/02_silver_and_gold.sql) in a UTC SQL session. Its final query reports accepted rows and the reason for each rejection. Ambiguous duplicate IDs are kept in the quality view and excluded from Gold.

The Gold view exposes reporting machine counts, average vibration, maximum temperature, and the share of simulator-generated flags. Confirm that the total Gold event count agrees with the number of accepted events. The [verification notes](#verification) describe the local check.

## Verification

The SQL was exercised locally against a fixture containing duplicate IDs, rejected measurements, and events across separate hours. Execute the same quality and reconciliation checks in Databricks after running the Bronze notebook in your workspace.

## Visual evidence

When executed in Databricks, the generator displays sample telemetry rows and the `failure_flag` count. This repository does not yet include a static dashboard image or a public interactive endpoint.

## Limitations and next steps

- The data is synthetic and does not represent a live plant, sensor network, or maintenance history.
- The Silver and Gold outputs are views. Production monitoring, operational dashboards and predictive modelling are outside the current scope.
- The failure label is generated from simulator thresholds and must not be interpreted as a measured failure rate.
- A production implementation would need source lineage, schema contracts, data-quality gates, access controls, drift monitoring, and validation against real equipment outcomes.

## Author

**Hazim Ali** — Artificial Intelligence: Development and Applications student at Sheridan College with a mechanical-engineering and industrial-systems/technical-operations background.
