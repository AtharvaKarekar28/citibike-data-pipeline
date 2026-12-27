"""
load_trips.py
Downloads one month of Citi Bike trip data and loads it into Postgres (raw.trips).

Usage:
    python scripts/load_trips.py 202509

What it does:
    1. EXTRACT  - download the month's zip file (skips if already downloaded)
    2. LOAD     - stream every CSV inside the zip into Postgres using COPY (fast)
    3. LOG      - record how many rows were read and inserted in raw.load_log

It is IDEMPOTENT: running it twice for the same month adds 0 new rows,
because ride_id is the primary key and we use ON CONFLICT DO NOTHING.
(Interviewers love this word. It means "safe to re-run".)
"""

import io
import os
import sys
import zipfile
from pathlib import Path

import psycopg
import requests

# ---------- Settings ----------
BASE_URL = "https://s3.amazonaws.com/tripdata"   # Citi Bike's public download bucket
DATA_DIR = Path("data/raw")                      # where zip files are saved (ignored by Git)

# The 13 columns in the current Citi Bike format, in order.
EXPECTED_COLUMNS = [
    "ride_id", "rideable_type", "started_at", "ended_at",
    "start_station_name", "start_station_id", "end_station_name", "end_station_id",
    "start_lat", "start_lng", "end_lat", "end_lng", "member_casual",
]


def get_connection():
    """Connect to Postgres using values from environment variables (or defaults)."""
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        user=os.getenv("POSTGRES_USER", "citibike"),
        password=os.getenv("POSTGRES_PASSWORD", "citibike_pw"),
        dbname=os.getenv("POSTGRES_DB", "citibike"),
    )


# ---------- 1. EXTRACT ----------
def download_month(month: str) -> Path:
    """Download the zip for a month like '202509'. Returns the local file path."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = DATA_DIR / f"{month}-citibike-tripdata.zip"

    if zip_path.exists():
        print(f"[extract] Already downloaded: {zip_path}")
        return zip_path

    # Citi Bike has used two file names over the years, so we try both.
    candidates = [
        f"{BASE_URL}/{month}-citibike-tripdata.zip",
        f"{BASE_URL}/{month}-citibike-tripdata.csv.zip",
    ]
    for url in candidates:
        print(f"[extract] Trying {url}")
        resp = requests.get(url, stream=True, timeout=60)
        if resp.status_code == 200:
            with open(zip_path, "wb") as f:
                # Download in 1 MB chunks so we never hold the whole file in memory
                for chunk in resp.iter_content(chunk_size=1024 * 1024):
                    f.write(chunk)
            size_mb = zip_path.stat().st_size / 1e6
            print(f"[extract] Saved {zip_path} ({size_mb:.0f} MB)")
            return zip_path

    sys.exit(f"[extract] No file found for {month}. Check the month at {BASE_URL}/index.html")


def iter_csv_files(zf: zipfile.ZipFile, prefix: str = ""):
    """
    Yield (name, file-object) for every CSV in the zip.
    Handles two quirks of Citi Bike files:
      - big months are split into several CSVs (_1.csv, _2.csv, ...)
      - some zips contain another zip inside
    """
    for name in zf.namelist():
        if name.startswith("__MACOSX") or name.endswith("/"):
            continue                                   # skip Mac junk files and folders
        if name.lower().endswith(".zip"):
            inner = zipfile.ZipFile(io.BytesIO(zf.read(name)))   # open the zip-inside-a-zip
            yield from iter_csv_files(inner, prefix=f"{prefix}{name}/")
        elif name.lower().endswith(".csv"):
            yield f"{prefix}{name}", zf.open(name)


# ---------- 2. LOAD ----------
def load_csv(conn, month: str, csv_name: str, csv_file) -> None:
    """Stream one CSV into raw.trips via a temporary staging table."""
    # Read and check the header row first
    header = csv_file.readline().decode("utf-8-sig").strip()
    columns = [c.strip().strip('"') for c in header.split(",")]
    if columns != EXPECTED_COLUMNS:
        print(f"[load] SKIPPING {csv_name}: unexpected columns {columns[:4]}...")
        return

    with conn.cursor() as cur:
        # Staging table: lives only for this transaction, same columns as raw.trips
        cur.execute("""
            CREATE TEMP TABLE stg_trips (LIKE raw.trips INCLUDING DEFAULTS)
            ON COMMIT DROP
        """)

        # COPY = Postgres's bulk loader, much faster than row-by-row INSERTs
        copy_sql = f"COPY stg_trips ({', '.join(EXPECTED_COLUMNS)}) FROM STDIN WITH (FORMAT csv)"
        with cur.copy(copy_sql) as copy:
            while chunk := csv_file.read(1024 * 1024):   # 1 MB at a time
                copy.write(chunk)

        cur.execute("SELECT count(*) FROM stg_trips")
        rows_in_file = cur.fetchone()[0]

        # Move rows into the real table. Rows whose ride_id already exists are skipped.
        cur.execute(f"""
            INSERT INTO raw.trips ({', '.join(EXPECTED_COLUMNS)}, _source_file)
            SELECT {', '.join(EXPECTED_COLUMNS)}, %s
            FROM stg_trips
            ON CONFLICT (ride_id) DO NOTHING
        """, (csv_name,))
        rows_inserted = cur.rowcount

        # ---------- 3. LOG ----------
        cur.execute("""
            INSERT INTO raw.load_log (month, source_file, rows_in_file, rows_inserted)
            VALUES (%s, %s, %s, %s)
        """, (month, csv_name, rows_in_file, rows_inserted))

    conn.commit()   # everything above succeeds together, or nothing is saved
    print(f"[load] {csv_name}: read {rows_in_file:,} rows, inserted {rows_inserted:,} new")


def main():
    if len(sys.argv) != 2 or not (sys.argv[1].isdigit() and len(sys.argv[1]) == 6):
        sys.exit("Usage: python scripts/load_trips.py YYYYMM   (example: 202509)")
    month = sys.argv[1]

    zip_path = download_month(month)

    with get_connection() as conn, zipfile.ZipFile(zip_path) as zf:
        for csv_name, csv_file in iter_csv_files(zf):
            with csv_file:
                load_csv(conn, month, csv_name, csv_file)

    print("[done] Month loaded. Now run the checks in sql/checks/01_profile.sql")


if __name__ == "__main__":
    main()
