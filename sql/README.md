# F1 Telemetry Intelligence: SQL Query Suite Catalog

**Project:** F1 Telemetry Intelligence  
**Component:** Relational Database Engineering (`f1_telemetry` on PostgreSQL 16.8)  
**Host / Port:** `localhost:5432`  

---

## 1. Overview and Architecture

The `sql/` directory provides a comprehensive, production-grade collection of DDL, integrity constraints, ingestion scripts, and advanced analytical queries. All queries are designed specifically for native execution on **PostgreSQL 16.8** and are executed programmatically via `src/database/query_runner.py`.

### Script Organization

| File | Category / Purpose | Key Concepts & Techniques | Benchmark Avg Exec | Row Output |
|---|---|---|---:|---:|
| `01_create_database.sql` | Database Initialization | `CREATE DATABASE`, conditional database existence | < 1 ms | DDL |
| `02_create_tables.sql` | Relational DDL Schema | 6 normalized tables, composite PKs, FKs with `ON DELETE CASCADE` | 15 ms | DDL |
| `03_constraints_and_indexes.sql` | Constraints & Indexes | Physical `CHECK` bounds, partial B-Tree indexes, composite indexes | 24 ms | DDL |
| `04_data_loading.sql` | Reference Seeding | `INSERT ... ON CONFLICT DO UPDATE`, client-side CSV copy | 2 ms | 22 rows |
| `05_basic_analysis.sql` | Category A: Basic SQL | `SELECT`, `WHERE`, `ORDER BY`, `DISTINCT`, `LIMIT`, `OFFSET`, `CASE WHEN`, `COALESCE`, `NULLIF` | 17.9 ms | 150 rows |
| `06_joins_and_aggregations.sql` | Category B & C: Joins & Aggregations | `INNER JOIN`, `LEFT JOIN` (inactive OCO detection), `FULL OUTER JOIN`, `Self Joins`, multi-table joins, 9 core aggregation suites | 8.0 ms | 269 rows |
| `07_cte_analysis.sql` | Category D: Subqueries & CTEs | Scalar subqueries, correlated subqueries, nested `FROM` derived tables, single & chained CTEs | 3.1 ms | 127 rows |
| `08_window_functions.sql` | Category E: Window Functions | `ROW_NUMBER`, `RANK`, `DENSE_RANK`, `LAG`, `LEAD`, `NTILE`, running totals (`UNBOUNDED PRECEDING`), centered moving averages | 24.8 ms | 180 rows |
| `09_advanced_telemetry_analysis.sql` | Categories 6 & 7: Telemetry Analytics | Speed-trap extraction, corner apex deltas, regime-isolated sector pace, 100m distance-binned head-to-head, Turn 6 heavy braking | 16.1 ms | 207 rows |
| `10_data_quality_checks.sql` | Quality & Schema Audits | Null audits across signals, physical speed/accel bounds, gear validation (1..8), orphan row audits, PK uniqueness | 33.6 ms | 30 rows |
| `11_performance_optimization.sql` | Category F: Query Optimization | `EXPLAIN (ANALYZE, BUFFERS, COSTS)`, index scan vs sequential scan, Hash Join evaluation, memory buffers | 5.1 ms | 92 rows |

---

## 2. Categorical SQL Implementation Details

### A. Basic SQL (`05_basic_analysis.sql`)
- **Filtering & Projections:** Isolating `COMPLETE_FLYING_LAP` cohorts to eliminate safety car and in/out lap noise.
- **Null & Boundary Handling:** `COALESCE(dynamics_regime, 'UNKNOWN')`, `NULLIF(speed_min_kmh, 0.0)`, and boolean flag checks (`IS NULL`).
- **Conditional Logic:** `CASE WHEN` classifying corner severity based on apex velocity ($< 100\text{ km/h}$ hairpin, $100 - 180\text{ km/h}$ medium, $> 180\text{ km/h}$ sweeper).
- **Pagination:** Deterministic sorting with `LIMIT` and `OFFSET`.

### B. Relational Joins (`06_joins_and_aggregations.sql`)
- **INNER JOIN:** Multi-table joins between `drivers`, `laps`, `sectors`, and `corners`.
- **LEFT JOIN:** Driver roster vs. session laps, detecting non-participating drivers (Esteban Ocon `OCO` with 0 completed laps).
- **FULL OUTER JOIN:** Cohort presence comparison across Lap 4 and Lap 5.
- **Self Joins:** Joining `laps curr` to `laps prev` on `curr.driver_id = prev.driver_id AND curr.lap_number = prev.lap_number + 1` to compute lap-to-lap evolution $\Delta t = t_{curr} - t_{prev}$.
- **Multi-Table Hierarchical Joins:** 4-table hierarchy (`drivers` $\to$ `laps` $\to$ `sectors` $\to$ `corners`).

### C. Aggregations (`06_joins_and_aggregations.sql`)
- **Driver Average & Maximum Speed:** Mean and peak speed per driver on clean flying laps.
- **Lap Duration:** Minimum, mean, and maximum flying lap times.
- **Sector Performance:** Best and mean sector times for Sectors 1, 2, and 3.
- **Corner Performance:** Entry, apex, and exit speeds, speed loss, and minimum turn radius.
- **Braking Statistics:** Braking duration, braking %, braking events count, mean and maximum peak deceleration G.
- **Throttle Statistics:** Full throttle % (WOT), mean throttle %, and throttle transition count.
- **DRS Usage:** Active sample count, DRS share %, and speed premium with DRS ON vs. DRS OFF.
- **Driver Head-to-Head Aggregations:** Multi-metric comparison matrix across top contenders (`VER`, `NOR`, `LEC`, `HAM`, `PIA`, `SAI`, `RUS`).

### D. Subqueries and CTEs (`07_cte_analysis.sql`)
- **Scalar Subqueries:** Computing session-wide benchmark lap time and mean lap time directly in `SELECT` and `HAVING` clauses.
- **Correlated Subqueries:** Correlating outer query `l1` with inner query `l2` on `driver_id` to extract each driver's fastest lap without window functions.
- **Nested Queries:** Subquery in `FROM` clause calculating per-driver sector bests before joining team metadata.
- **Common Table Expressions:** Single CTEs for driver baseline consistency and standard deviation.
- **Chained Multiple CTEs:** Three-tier CTE chaining (`session_benchmark` $\to$ `driver_best_laps` $\to$ deficit calculation).

### E. Window Functions (`08_window_functions.sql`)
- **Rankings:** `RANK() OVER (ORDER BY lap_time_s ASC)` for session-wide rank; `DENSE_RANK() OVER (PARTITION BY d.team ORDER BY lap_time_s ASC)` for intra-team rank; `ROW_NUMBER() OVER (PARTITION BY driver_id ORDER BY lap_time_s ASC)` for personal best ordering.
- **Deltas:** `LAG(speed_kmh, 1)` and `LEAD(speed_kmh, 1)` for sample-to-sample kinematic delta $\Delta v = v_i - v_{i-1}$.
- **Moving Averages:** 5-sample centered rolling window `AVG(speed_kmh) OVER (ROWS BETWEEN 2 PRECEDING AND 2 FOLLOWING)` for sensor noise filtering.
- **Cumulative Running Totals:** `MAX(speed_kmh) OVER (ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)` and running cumulative full-throttle time.
- **Percentile Segmentation:** `NTILE(4)` quartiles and `CUME_DIST()` cumulative distribution of corner apex speeds.

### F. Query Optimization & EXPLAIN ANALYZE (`11_performance_optimization.sql`)
- **Spatial Lookup Evaluation:** Index Scan on `idx_telemetry_driver_lap_dist` executes in **0.105 ms** (6 buffer hits, 0 disk reads).
- **Clean Flying Lap Evaluation:** Bitmap Heap Scan on `idx_telemetry_classification` scans 26,371 rows in **12.136 ms** (quicksort memory 26 kB).
- **Corner Apex Evaluation:** Index Scan on `idx_telemetry_corner_apex` executes in **0.578 ms**.
- **Multi-Table Join Evaluation:** Hash Join between `drivers`, `laps`, and `sectors` executes in **0.444 ms**.
- **Window Function Evaluation:** Two-tier `WindowAgg` with in-memory quicksort executes in **0.159 ms**.
