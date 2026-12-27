# Citi Bike Data Pipeline

An end-to-end, open-source data pipeline and analytics project on NYC Citi Bike trip data.
Goal: find **station imbalance** (stations that run empty or full) to support bike rebalancing.

**Stack (built step by step):** Docker · PostgreSQL · Python · dbt · Airflow · Spark · Metabase

## Architecture (Step 1)

```
Citi Bike monthly zip  -->  Python loader (COPY)  -->  Postgres raw.trips  -->  SQL profiling
     (extract)                  (load)                   (raw layer)
```

## Progress
- [x] Step 1: Docker + Postgres, raw load of one month, data profiling
- [ ] Step 2: dbt staging + marts (clean types, star schema, tests)
- [ ] Step 3: Airflow orchestration (monthly schedule, retries, backfill)
- [ ] Step 4: Metabase dashboard + NOAA weather source
- [ ] Step 5: Spark for full-year history

---

## Step 1: Run it yourself

### 0. Open in Codespaces
Green **Code** button -> **Codespaces** -> **Create codespace** (2-core is enough for this step).

### 1. Set up environment variables
```bash
cp .env.example .env
```

### 2. Start Postgres
```bash
docker compose up -d
docker compose ps          # STATUS should say "healthy" after ~10 seconds
```

### 3. Install Python packages
```bash
pip install -r requirements.txt
```

### 4. Load one month of data
```bash
python scripts/load_trips.py 202509
```
Takes a few minutes. Run it **a second time** and you'll see `inserted 0 new`, which proves the load is idempotent (safe to re-run).

### 5. Explore the data
Open a SQL shell:
```bash
docker exec -it citibike_postgres psql -U citibike -d citibike
```
Then paste queries from `sql/checks/01_profile.sql` one at a time. (`\q` to exit.)

Or run them all at once:
```bash
docker exec -i citibike_postgres psql -U citibike -d citibike < sql/checks/01_profile.sql
```

### 6. Save your work and stop
```bash
git add . && git commit -m "Step 1: Postgres raw layer and profiling" && git push
docker compose down        # data is kept in the Docker volume
```
Then stop the codespace (Codespaces menu -> Stop) to save free hours.

## Key design decisions
- **ELT, not ETL:** raw data is loaded as-is (all TEXT columns) so a bad value never breaks the load; cleaning happens later in dbt.
- **Idempotent loads:** `ride_id` is the primary key, and inserts use `ON CONFLICT DO NOTHING`.
- **Bulk loading with COPY:** streams files in 1 MB chunks instead of row-by-row inserts.
- **Audit log:** every file load is recorded in `raw.load_log`.
- **Handles real-world file quirks:** months split into multiple CSVs, zips nested inside zips.

## Data source
[Citi Bike System Data](https://citibikenyc.com/system-data), used under the Citi Bike Data Use Policy.
