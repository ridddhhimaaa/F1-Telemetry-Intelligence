# F1 Telemetry Intelligence: Relational Data Loading Pipeline

**Module:** `src/database/load_data.py`  
**Target RDBMS:** PostgreSQL 16.8 (with SQLite fallback support)  
**Database Name:** `f1_telemetry`  

---

## 1. Overview and Ingestion Architecture

The data loading pipeline transforms processed Parquet feature stores into normalized relational tables in PostgreSQL. The pipeline is designed for **transaction safety**, **idempotency**, **deterministic mapping**, and **zero production data loss**.

```
Parquet Feature Stores                  Ingestion Engine                  PostgreSQL Relational DB
----------------------                  ----------------                  ------------------------
lap_features.parquet      --------->    Type Casting &        --------->  laps (96 rows)
sector_features.parquet   --------->    Column Mapping        --------->  sectors (288 rows)
corner_features.parquet   --------->    Chunking (10,000)     --------->  corners (1,469 rows)
telemetry_features.parquet--------->    Transaction Bounds    --------->  telemetry_features (72,476 rows)
processed_race_laps.pq    --------->    ON CONFLICT Rules     --------->  drivers (21) / races (1)
```

---

## 2. Ingestion Stages & Dataset-to-Table Mappings

### 2.1 Metadata Reference Tables: `races` and `drivers`
- **Race Seeding:** Populates canonical identifier `'2024_abu_dhabi'` with circuit dimensions ($5,281.0\text{ m}$), round number (24), and season year (2024).
  - Enforces `UNIQUE (year, round_number)` to prevent legacy duplicates (`ABU_DHABI_2024`).
- **Driver Seeding:** Loads the canonical 21-driver reference catalog (including Esteban Ocon `OCO`), parsed from `sql/04_data_loading.sql` and enriched with active session metadata from `processed_race_laps.parquet`. This ensures drivers without active race laps remain in the reference catalog.
  - Uses `ON CONFLICT (driver_id) DO UPDATE SET team = EXCLUDED.team, driver_number = EXCLUDED.driver_number` to ensure idempotent execution without primary key violations.

### 2.2 Lap Features: `laps`
- **Source:** `data/processed/features/lap_features.parquet` (96 rows $\times$ 34 columns).
- **Renaming Dictionary:** Maps PascalCase parquet fields (`Speed_Mean_kmh`, `FullThrottle_Pct`, `Braking_Duration_s`) to snake_case relational columns (`speed_mean_kmh`, `full_throttle_pct`, `braking_duration_s`).
- **Null Handling:** `lap_time_s` is preserved as `NULL` for Sergio Perez (`PER`) Lap 1 DNF. All non-timed signals remain compliant with physical constraints.

### 2.3 Sector Features: `sectors`
- **Source:** `data/processed/features/sector_features.parquet` (288 rows $\times$ 15 columns).
- **Relational Integrity:** Foreign key `(driver_id, lap_number)` enforces exact parent linkage to `laps`. Exactly 3 sectors are ingested per lap.

### 2.4 Corner Performance Features: `corners`
- **Source:** `data/processed/features/corner_features.parquet` (1,469 rows $\times$ 15 columns).
- **Primary Key:** Uses auto-incrementing `corner_record_id SERIAL PRIMARY KEY`.

### 2.5 High-Frequency Telemetry: `telemetry_features`
- **Source:** `data/processed/features/telemetry_features.parquet` (72,476 rows $\times$ 99 columns).
- **Chunking Strategy:** Ingested in sequential blocks of **10,000 rows** using `DataFrame.to_sql(..., method='multi', chunksize=10000)` to optimize network packet size, minimize connection memory buffers, and prevent client socket timeouts.
- **Type Conversions:**
  - `Time` timedelta converted to floating-point seconds (`dt.total_seconds()`).
  - Integer conversions for binary indicators: `is_braking`, `is_full_throttle`, `is_pedal_overlap`, `is_gear_shift`.
  - Clipping: Throttle percentages clipped to physical boundary $[0.0, 100.0]\%$.
  - Corner and braking IDs filled with `0` for straight-line non-corner zones.

---

## 3. Transaction Management & Rollback Guarantees

1. **Context-Managed Transactions:** All write operations execute within SQLAlchemy `engine.begin()` blocks.
   - If an error occurs midway through loading a table or batch, PostgreSQL executes an immediate `ROLLBACK`.
   - The transaction state is strictly all-or-nothing (atomic).
2. **Safe Test Isolation:**
   - To test the ingestion pipeline without endangering the production canonical dataset, automated test suites execute inside an isolated PostgreSQL schema (`CREATE SCHEMA test_loader_isolation;`).
   - The production `public` schema row counts (1, 21, 96, 288, 1469, 72476) remain 100% untouched and audited.

---

## 4. Pipeline Execution Commands

### Execute Programmatic Python Loader
```powershell
Set-Location "c:\Users\Riddhima\OneDrive\Desktop\F1-Telemetry-Intelligence"
.\.venv\Scripts\python.exe -m src.database.load_data
```

### Expected Output Summary
```text
[INFO] Drivers count: 21 (expected 21)
[INFO] Laps count: 96 (expected 96)
[INFO] Sectors count: 288 (expected 288)
[INFO] Corners count: 1469 (expected 1469)
[INFO] Telemetry count: 72476 (expected 72476)
```
