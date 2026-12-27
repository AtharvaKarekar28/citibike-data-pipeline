-- 01_create_raw.sql
-- Runs automatically the FIRST time the Postgres container starts.
-- Creates the "raw" layer: data stored exactly as it arrives, no cleaning.
-- (Cleaning happens later in dbt. This is the "ELT" pattern: Extract, Load, then Transform.)

CREATE SCHEMA IF NOT EXISTS raw;

-- Every column is TEXT on purpose: a bad value (e.g. a broken date) can never
-- make the load fail. We convert to proper types later, in dbt.
CREATE TABLE IF NOT EXISTS raw.trips (
    ride_id             TEXT PRIMARY KEY,   -- unique per trip -> stops duplicates
    rideable_type       TEXT,
    started_at          TEXT,
    ended_at            TEXT,
    start_station_name  TEXT,
    start_station_id    TEXT,
    end_station_name    TEXT,
    end_station_id      TEXT,
    start_lat           TEXT,
    start_lng           TEXT,
    end_lat             TEXT,
    end_lng             TEXT,
    member_casual       TEXT,
    -- metadata columns (start with _ so they're easy to spot)
    _source_file        TEXT,                       -- which CSV the row came from
    _loaded_at          TIMESTAMPTZ DEFAULT now()   -- when we loaded it
);

-- A log of every load, so we can audit what happened and when.
CREATE TABLE IF NOT EXISTS raw.load_log (
    load_id        SERIAL PRIMARY KEY,
    month          TEXT,          -- e.g. '202509'
    source_file    TEXT,          -- CSV name inside the zip
    rows_in_file   INTEGER,       -- rows read from the CSV
    rows_inserted  INTEGER,       -- new rows actually added (re-runs add 0)
    loaded_at      TIMESTAMPTZ DEFAULT now()
);
