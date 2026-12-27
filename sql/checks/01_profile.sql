-- 01_profile.sql
-- First look at the data: is it complete, and what does it look like?
-- Run all:   docker exec -i citibike_postgres psql -U citibike -d citibike < sql/checks/01_profile.sql
-- Or open psql and paste one query at a time (better for learning).

-- 1. What did each load do? (re-runs should show rows_inserted = 0)
SELECT month, source_file, rows_in_file, rows_inserted, loaded_at
FROM raw.load_log
ORDER BY load_id;

-- 2. Total rows
SELECT count(*) AS total_trips FROM raw.trips;

-- 3. Date range (cast TEXT -> timestamp just for this check)
SELECT min(started_at::timestamp) AS first_trip,
       max(started_at::timestamp) AS last_trip
FROM raw.trips;

-- 4. Missing values in key columns (count + % of all rows)
SELECT
    count(*) FILTER (WHERE start_station_id IS NULL OR start_station_id = '') AS missing_start_station,
    count(*) FILTER (WHERE end_station_id   IS NULL OR end_station_id   = '') AS missing_end_station,
    count(*) FILTER (WHERE end_lat          IS NULL OR end_lat          = '') AS missing_end_coords,
    round(100.0 * count(*) FILTER (WHERE end_station_id IS NULL OR end_station_id = '')
          / count(*), 2) AS pct_missing_end_station
FROM raw.trips;

-- 5. Member vs casual riders
SELECT member_casual, count(*) AS trips,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct
FROM raw.trips
GROUP BY member_casual
ORDER BY trips DESC;

-- 6. Classic vs electric bikes
SELECT rideable_type, count(*) AS trips
FROM raw.trips
GROUP BY rideable_type
ORDER BY trips DESC;

-- 7. Suspicious trip durations (data-quality red flags)
SELECT
    count(*) FILTER (WHERE ended_at::timestamp <  started_at::timestamp)                   AS ends_before_start,
    count(*) FILTER (WHERE ended_at::timestamp - started_at::timestamp < interval '1 minute') AS under_1_min,
    count(*) FILTER (WHERE ended_at::timestamp - started_at::timestamp > interval '1 day')    AS over_1_day
FROM raw.trips;

-- 8. Busiest 10 start stations (first hint of the station-imbalance story)
SELECT start_station_name, count(*) AS trips_started
FROM raw.trips
WHERE start_station_name IS NOT NULL AND start_station_name <> ''
GROUP BY start_station_name
ORDER BY trips_started DESC
LIMIT 10;

-- 9. Trips by hour of day
SELECT extract(hour FROM started_at::timestamp) AS hour, count(*) AS trips
FROM raw.trips
GROUP BY hour
ORDER BY hour;
