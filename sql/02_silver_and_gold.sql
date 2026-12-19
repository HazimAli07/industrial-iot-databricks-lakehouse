-- Run after the Bronze notebook. Set the SQL warehouse session time zone to UTC.
-- The Bronze table remains the source of record for accepted and rejected events.
CREATE OR REPLACE VIEW workspace.industrial_iot.silver_equipment_telemetry_quality AS
WITH numbered AS (
    SELECT
        event_id, machine_id, plant_id, equipment_type, event_timestamp,
        process_temperature_c, rotational_speed_rpm, torque_nm, tool_wear_min,
        vibration_mm_s, pressure_bar, failure_flag, source_system,
        COUNT(*) OVER (PARTITION BY event_id) AS rows_per_event_id
    FROM workspace.industrial_iot.bronze_equipment_telemetry
)
SELECT
    *,
    CASE
        WHEN event_id IS NULL OR event_id < 0 THEN 'invalid_event_id'
        WHEN rows_per_event_id > 1 THEN 'duplicate_event_id'
        WHEN machine_id IS NULL OR TRIM(machine_id) = ''
          OR plant_id IS NULL OR TRIM(plant_id) = ''
          OR equipment_type IS NULL OR equipment_type NOT IN ('Pump', 'Compressor', 'Motor', 'Turbine')
          OR event_timestamp IS NULL THEN 'invalid_identity_or_time'
        WHEN source_system IS NULL OR source_system <> 'synthetic_iot_gateway'
          OR failure_flag IS NULL OR failure_flag NOT IN (0, 1) THEN 'invalid_source_or_label'
        WHEN process_temperature_c IS NULL OR NOT (process_temperature_c BETWEEN -60 AND 150)
          OR rotational_speed_rpm IS NULL OR NOT (rotational_speed_rpm BETWEEN 0 AND 20000)
          OR torque_nm IS NULL OR NOT (torque_nm BETWEEN 0 AND 500)
          OR tool_wear_min IS NULL OR NOT (tool_wear_min BETWEEN 0 AND 10000)
          OR vibration_mm_s IS NULL OR NOT (vibration_mm_s BETWEEN 0 AND 100)
          OR pressure_bar IS NULL OR NOT (pressure_bar BETWEEN 0 AND 100) THEN 'invalid_telemetry'
        ELSE 'accepted'
    END AS quality_status
FROM numbered;

CREATE OR REPLACE VIEW workspace.industrial_iot.gold_hourly_equipment_summary AS
SELECT
    DATE_TRUNC('hour', event_timestamp) AS hour_utc,
    plant_id,
    equipment_type,
    COUNT(*) AS events,
    COUNT(DISTINCT machine_id) AS machines_reporting,
    AVG(vibration_mm_s) AS mean_vibration_mm_s,
    MAX(process_temperature_c) AS maximum_process_temperature_c,
    SUM(failure_flag) AS simulated_flags,
    1.0 * SUM(failure_flag) / COUNT(*) AS simulated_flag_share
FROM workspace.industrial_iot.silver_equipment_telemetry_quality
WHERE quality_status = 'accepted'
GROUP BY DATE_TRUNC('hour', event_timestamp), plant_id, equipment_type;

-- Check rejected rows before reporting from the Gold view.
SELECT quality_status, COUNT(*) AS events
FROM workspace.industrial_iot.silver_equipment_telemetry_quality
GROUP BY quality_status
ORDER BY events DESC, quality_status;
