# F1 Telemetry Intelligence: Query Execution & Benchmarking Guide

**Database:** `f1_telemetry` on PostgreSQL 16.8 (`localhost:5432`)  
**Runner Module:** `src/database/query_runner.py`  
**Execution Outputs:** `reports/feature_engineering/sql_execution/`  

---

## 1. Execution Modes

The SQL suite can be executed through three official environments:
1. **Automated Python Runner:** Full programmatic batch execution, CSV exports, timing benchmarks, and execution logging.
2. **Interactive `psql` Terminal:** Native command-line interactive queries and EXPLAIN ANALYZE debugging.
3. **VS Code SQLTools Extension:** Visual IDE interface for query inspection and graphical execution plans.

---

## 2. Automated Python Execution (`query_runner.py`)

The query runner executes all SQL files in sequence, measures execution time using `time.perf_counter()`, exports individual query outputs to CSV, and generates summary benchmark logs.

### Run All 7 Analytical SQL Scripts
```powershell
Set-Location "c:\Users\Riddhima\OneDrive\Desktop\F1-Telemetry-Intelligence"
$env:PYTHONPATH="."
.\.venv\Scripts\python.exe -m src.database.query_runner
```

### Generated Deliverables
Outputs are saved directly to `reports/feature_engineering/sql_execution/`:
- `sql_benchmarks.csv`: Tabular benchmark summary (query name, row count, execution time in seconds).
- `sql_execution_log.txt`: Full text log containing execution headers, query previews, and first 10 rows of output.
- `05_basic_analysis_q01.csv` through `11_performance_optimization_q05.csv`: 50 exported CSV tables.

### Execution Benchmarks Summary
- Total Queries Executed: **50**
- Total Rows Generated: **1,055**
- Overall Execution Time: **~0.76 seconds** across all 50 complex analytical queries.

---

## 3. Interactive CLI Execution via `psql`

To run queries interactively or inspect execution plans using native PostgreSQL client tools:

### Connect to the Database
```powershell
C:\Users\Riddhima\pgsql\bin\psql.exe -U postgres -h localhost -d f1_telemetry
```

### Execute a Script File
```sql
\i sql/08_window_functions.sql
```

### Inspect Query Execution Plan
```sql
EXPLAIN (ANALYZE, BUFFERS, COSTS)
SELECT driver_id, MAX(speed_kmh) 
FROM telemetry_features 
WHERE lap_classification = 'COMPLETE_FLYING_LAP' 
GROUP BY driver_id;
```

### Export Single Query Result to CSV
```sql
\copy (SELECT * FROM laps WHERE lap_classification = 'COMPLETE_FLYING_LAP') TO 'clean_laps.csv' WITH CSV HEADER;
```

---

## 4. Visual Execution via VS Code SQLTools Extension

1. Install the VS Code extension: `SQLTools` (`mtxr.sqltools`) and `SQLTools PostgreSQL/Cockroach Driver` (`mtxr.sqltools-driver-pg`).
2. Add connection settings in `.vscode/settings.json`:
   ```json
   {
     "sqltools.connections": [
       {
         "name": "F1 Telemetry PostgreSQL",
         "dialect": "PostgreSQL",
         "server": "localhost",
         "port": 5432,
         "database": "f1_telemetry",
         "username": "postgres"
       }
     ]
   }
   ```
3. Open any `.sql` file in the `sql/` directory and click **Run on active connection** (`Ctrl+E Ctrl+E`).
