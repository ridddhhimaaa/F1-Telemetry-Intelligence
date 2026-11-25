# F1 Telemetry Intelligence: Relational Database Schema Documentation

**Database:** `f1_telemetry`  
**RDBMS:** PostgreSQL 16.8 (x86_64-pc-windows-msvc)  
**Host / Port:** `localhost:5432`  
**Character Encoding:** `UTF-8`  
**Collation:** `English_United States.1252`  

---

## 1. Schema Overview and Entity-Relationship Architecture

The relational schema implements a 3rd Normal Form (3NF) relational architecture for Formula 1 telemetry, timing sectors, corner performance events, and driver/race metadata.

```
                      +------------------+
                      |      races       |
                      +------------------+
                      | PK: race_id      |
                      | UQ: (year, round)|
                      +------------------+
                               |
                               | (contextual event reference)
                               v
+------------------+  1:N   +------------------+
|     drivers      |------->|       laps       |
+------------------+        +------------------+
| PK: driver_id    |        | PK: (driver_id,  |
+------------------+        |      lap_number) |
                            +------------------+
                               |        |       |
                               | 1:N    | 1:N   | 1:N
                               v        v       v
+------------------+  +------------------+  +----------------------+
|     sectors      |  |     corners      |  |  telemetry_features  |
+------------------+  +------------------+  +----------------------+
| PK: (driver_id,  |  | PK: corner_record|  | PK: telemetry_id     |
|      lap_number, |  |     _id          |  | FK: (driver_id,      |
|      sector)     |  | FK: (driver_id,  |  |      lap_number)     |
| FK: (driver_id,  |  |      lap_number) |  +----------------------+
|      lap_number) |  +------------------+
+------------------+
```

---

## 2. Table Specifications

### 2.1 Table: `races`
Stores Grand Prix event and circuit metadata. Exactly 1 canonical record is maintained for the 2024 Abu Dhabi Grand Prix.

| Column | Data Type | Nullable | Default | Constraints / Descriptions |
|---|---|:---:|---|---|
| `race_id` | `VARCHAR(30)` | NO | None | **Primary Key**. Canonical identifier: `2024_abu_dhabi`. |
| `event_name` | `VARCHAR(100)` | NO | None | Event title: `Abu Dhabi Grand Prix`. |
| `circuit_name` | `VARCHAR(100)` | NO | None | Circuit venue: `Yas Marina Circuit`. |
| `year` | `INTEGER` | NO | None | Championship season year: `2024`. |
| `round_number` | `INTEGER` | YES | None | Championship round: `24`. |
| `circuit_length_m` | `DOUBLE PRECISION` | YES | `5281.0` | Official track centerline length: `5281.0 m`. |

**Table Constraints:**
- `uq_race_year_round`: `UNIQUE (year, round_number)` enforces single race entry per Grand Prix round.

---

### 2.2 Table: `races_backup`
Retained for historical audit traceability from Phase 6.1 deduplication. Contains 2 rows (`2024_abu_dhabi` and legacy `ABU_DHABI_2024`) documenting the state before unique constraint enforcement.

---

### 2.3 Table: `drivers`
Stores Formula 1 driver identities, racing numbers, and team constructors. Contains 21 drivers (20 race participants + 1 inactive season reference `OCO`).

| Column | Data Type | Nullable | Default | Constraints / Descriptions |
|---|---|:---:|---|---|
| `driver_id` | `VARCHAR(3)` | NO | None | **Primary Key**. FIA 3-letter acronym (e.g. `VER`, `NOR`, `HAM`). |
| `driver_name` | `VARCHAR(100)` | YES | None | Full driver name. |
| `team` | `VARCHAR(50)` | YES | None | Constructor team (e.g. `Red Bull Racing`, `Ferrari`, `Mercedes`). |
| `driver_number` | `INTEGER` | YES | None | Permanent racing number (e.g. 1, 4, 16, 44). |

---

### 2.4 Table: `laps`
Stores lap-level summary metrics, lap classifications, timing intervals, and aggregated vehicle dynamics. Exactly 96 laps are recorded across 20 participating drivers.

| Column | Data Type | Nullable | Constraints / Descriptions |
|---|---|:---:|---|
| `driver_id` | `VARCHAR(3)` | NO | **Composite Primary Key (1/2)**. Foreign key $\to$ `drivers(driver_id) ON DELETE CASCADE`. |
| `lap_number` | `INTEGER` | NO | **Composite Primary Key (2/2)**. Racing lap index (1..5). |
| `lap_classification` | `VARCHAR(30)` | NO | `COMPLETE_FLYING_LAP`, `VSC_AFFECTED_LAP`, `START_LAP`, `DNF_OR_RETIRED`. |
| `lap_time_s` | `DOUBLE PRECISION` | YES | Official lap duration in seconds. NULL for Perez lap 1 DNF. |
| `telemetry_duration_s` | `DOUBLE PRECISION` | YES | Continuous telemetry span duration in seconds. |
| `lap_distance_m` | `DOUBLE PRECISION` | YES | Trajectory distance driven ($5,242.65\text{ m}$ average). |
| `speed_mean_kmh` | `DOUBLE PRECISION` | YES | Mean speed across the lap ($210 - 225\text{ km/h}$). |
| `speed_max_kmh` | `DOUBLE PRECISION` | YES | Maximum speed attained ($315 - 340\text{ km/h}$). |
| `speed_min_kmh` | `DOUBLE PRECISION` | YES | Minimum speed recorded ($65 - 80\text{ km/h}$). `CHECK (speed_min_kmh >= 0.0)`. |
| `speed_std_kmh` | `DOUBLE PRECISION` | YES | Standard deviation of speed signal. |
| `speed_median_kmh` | `DOUBLE PRECISION` | YES | 50th percentile median speed. |
| `full_throttle_pct` | `DOUBLE PRECISION` | YES | Percentage of lap at 100% throttle. `CHECK (0.0 <= full_throttle_pct <= 100.0)`. |
| `throttle_mean_pct` | `DOUBLE PRECISION` | YES | Mean throttle application percentage ($60 - 75\%$). |
| `throttle_transitions` | `INTEGER` | YES | Count of off-to-on throttle applications. |
| `braking_duration_s` | `DOUBLE PRECISION` | YES | Total seconds spent with brake pressure $> 0$. |
| `braking_pct` | `DOUBLE PRECISION` | YES | Percentage of lap spent braking ($12 - 18\%$). |
| `braking_events_count` | `INTEGER` | YES | Number of distinct braking events per lap. |
| `peak_decel_g` | `DOUBLE PRECISION` | YES | Peak deceleration in G ($4.5 - 5.8\text{G}$). |
| `peak_accel_g` | `DOUBLE PRECISION` | YES | Peak longitudinal acceleration in G. |
| `mean_accel_mps2` | `DOUBLE PRECISION` | YES | Mean longitudinal acceleration in $\text{m/s}^2$. |
| `gear_changes_count` | `INTEGER` | YES | Total gear shifts per lap ($50 - 65$). |
| `upshifts_count` | `INTEGER` | YES | Count of upshifts per lap. |
| `downshifts_count` | `INTEGER` | YES | Count of downshifts per lap. |
| `most_used_gear` | `INTEGER` | YES | Modal gear ($6, 7$, or $8$). `CHECK (0 <= most_used_gear <= 8)`. |
| `corners_count` | `INTEGER` | YES | Number of curvature-detected corner zones ($12 - 20$). |
| `mean_apex_speed_kmh` | `DOUBLE PRECISION` | YES | Average apex speed across all corners. |
| `min_apex_speed_kmh` | `DOUBLE PRECISION` | YES | Minimum apex speed (Turn 5 hairpin). |
| `sector1_duration_s` | `DOUBLE PRECISION` | YES | Sector 1 official timing duration ($17.5 - 19.5\text{ s}$). |
| `sector2_duration_s` | `DOUBLE PRECISION` | YES | Sector 2 official timing duration ($36.0 - 39.0\text{ s}$). |
| `sector3_duration_s` | `DOUBLE PRECISION` | YES | Sector 3 official timing duration ($35.0 - 38.0\text{ s}$). |
| `sample_count` | `INTEGER` | YES | Number of raw telemetry rows ($700 - 800$). |
| `sampling_frequency_hz` | `DOUBLE PRECISION` | YES | Effective sampling frequency ($\approx 8.5\text{ Hz}$). |

---

### 2.5 Table: `sectors`
Stores sector-level timing, speed, braking, and throttle features across official timing sectors 1, 2, and 3. Exactly 288 rows (96 laps $\times$ 3 sectors).

| Column | Data Type | Nullable | Constraints / Descriptions |
|---|---|:---:|---|
| `driver_id` | `VARCHAR(3)` | NO | **Composite Primary Key (1/3)**. |
| `lap_number` | `INTEGER` | NO | **Composite Primary Key (2/3)**. |
| `sector` | `INTEGER` | NO | **Composite Primary Key (3/3)**. Sector index ($1, 2, 3$). `CHECK (sector IN (1, 2, 3))`. |
| `sector_duration_s` | `DOUBLE PRECISION` | YES | Sector duration in seconds. |
| `speed_mean_kmh` | `DOUBLE PRECISION` | YES | Mean speed in sector. `CHECK (speed_mean_kmh >= 0.0)`. |
| `speed_max_kmh` | `DOUBLE PRECISION` | YES | Peak speed in sector. |
| `speed_min_kmh` | `DOUBLE PRECISION` | YES | Minimum speed in sector. `CHECK (speed_min_kmh >= 0.0)`. |
| `full_throttle_pct` | `DOUBLE PRECISION` | YES | Sector WOT percentage. |
| `throttle_mean_pct` | `DOUBLE PRECISION` | YES | Mean throttle percentage. |
| `braking_duration_s` | `DOUBLE PRECISION` | YES | Total braking duration in sector. |
| `peak_decel_g` | `DOUBLE PRECISION` | YES | Peak deceleration in sector. |
| `most_used_gear` | `INTEGER` | YES | Modal gear in sector. |
| `gear_shifts_count` | `INTEGER` | YES | Shifts in sector. |
| `corners_count` | `INTEGER` | YES | Detected corners in sector. |
| `samples_count` | `INTEGER` | YES | Sample count in sector. |

**Foreign Keys:**
- `FOREIGN KEY (driver_id, lap_number) REFERENCES laps(driver_id, lap_number) ON DELETE CASCADE`.

---

### 2.6 Table: `corners`
Stores individual corner traversal events derived from trajectory curvature analysis ($|\kappa| \ge 0.004\text{ m}^{-1}$). Exactly 1,469 corner traversal records.

| Column | Data Type | Nullable | Constraints / Descriptions |
|---|---|:---:|---|
| `corner_record_id` | `INTEGER` | NO | **Primary Key** (SERIAL auto-incrementing integer). |
| `driver_id` | `VARCHAR(3)` | NO | Foreign Key component $\to$ `laps`. |
| `lap_number` | `INTEGER` | NO | Foreign Key component $\to$ `laps`. |
| `corner_id` | `INTEGER` | NO | Sequential corner index on lap ($1..20$). |
| `turn_direction` | `VARCHAR(10)` | YES | Direction: `LEFT` or `RIGHT`. |
| `start_distance_m` | `DOUBLE PRECISION` | YES | Trajectory distance at corner entry. |
| `apex_distance_m` | `DOUBLE PRECISION` | YES | Trajectory distance at apex (maximum curvature). |
| `end_distance_m` | `DOUBLE PRECISION` | YES | Trajectory distance at corner exit. |
| `corner_length_m` | `DOUBLE PRECISION` | YES | Physical arc length of corner ($50 - 350\text{ m}$). |
| `entry_speed_kmh` | `DOUBLE PRECISION` | YES | Speed at corner entry. |
| `apex_speed_kmh` | `DOUBLE PRECISION` | YES | Speed at corner apex ($60 - 240\text{ km/h}$). |
| `exit_speed_kmh` | `DOUBLE PRECISION` | YES | Speed at corner exit. |
| `speed_loss_kmh` | `DOUBLE PRECISION` | YES | $\text{entry\_speed} - \text{apex\_speed}$. |
| `exit_accel_kmh` | `DOUBLE PRECISION` | YES | $\text{exit\_speed} - \text{apex\_speed}$. |
| `corner_duration_s` | `DOUBLE PRECISION` | YES | Duration spent in corner arc. |
| `min_radius_m` | `DOUBLE PRECISION` | YES | Minimum radius of curvature $R = 1/|\kappa|$ ($10 - 250\text{ m}$). |

**Foreign Keys:**
- `FOREIGN KEY (driver_id, lap_number) REFERENCES laps(driver_id, lap_number) ON DELETE CASCADE`.

---

### 2.7 Table: `telemetry_features`
High-frequency instantaneous telemetry observations (approx. 8.5 Hz nominal). Contains 72,476 rows across 54 relational columns representing continuous dynamics, kinematics, and vehicle sensor channels.

| Column Group | Columns | Data Types | Descriptions |
|---|---|---|---|
| **Primary Keys & FK** | `telemetry_id`, `driver_id`, `lap_number` | `BIGSERIAL`, `VARCHAR(3)`, `INT` | Unique row ID, composite FK $\to$ `laps`. |
| **Spatial Coordinates** | `distance_m`, `time_seconds`, `x_m`, `y_m`, `heading_deg` | `DOUBLE PRECISION` | Distance, timestamp, 2D coordinates, heading. |
| **Powertrain Signals** | `speed_kmh`, `rpm`, `gear`, `throttle_pct`, `is_braking`, `drs` | `DOUBLE PRECISION`, `INT` | Velocity, engine RPM, gear (1..8), throttle %, brake flag (0/1), DRS state. |
| **Geometry & Curvature**| `curvature_m_inv`, `radius_of_curvature_m`, `corner_id`, `is_corner_zone`, `is_corner_apex`, `turn_direction` | `DOUBLE PRECISION`, `INT`, `VARCHAR(10)` | Spatial track curvature, radius, corner zone indicators. |
| **Kinematics & G-Forces**| `accel_longitudinal_mps2`, `g_longitudinal`, `accel_lateral_mps2`, `g_lateral`, `g_combined` | `DOUBLE PRECISION` | Longitudinal and lateral accelerations, friction circle magnitude. |
| **Dynamics Regimes** | `is_accelerating`, `is_decelerating`, `is_coasting`, `dynamics_regime`, `accel_phase_duration_s`, `decel_phase_duration_s` | `INT`, `VARCHAR(30)`, `DOUBLE PRECISION` | Longitudinal vehicle regime flags and phase durations. |
| **Throttle Modulation** | `throttle_application_rate`, `throttle_release_rate`, `is_full_throttle`, `full_throttle_duration_s`, `full_throttle_cumulative_pct`, `throttle_transition_count` | `DOUBLE PRECISION`, `INT` | Throttle derivative metrics and WOT accumulation. |
| **Braking Events** | `braking_event_id`, `is_braking_onset`, `braking_duration_s`, `braking_distance_m`, `brake_event_peak_g`, `is_brake_release_phase`, `is_pedal_overlap` | `INT`, `DOUBLE PRECISION` | Segmented braking event metrics and trail-braking / overlap flags. |
| **Transmission Dynamics**| `ratio_rpm_per_kmh`, `rpm_change_rate_per_s`, `is_gear_shift`, `is_upshift`, `is_downshift`, `gear_change_count` | `DOUBLE PRECISION`, `INT` | Drivetrain ratio, shift detection, and shift frequency. |
| **Sector Context** | `sector`, `distance_in_sector_m`, `lap_classification` | `INT`, `DOUBLE PRECISION`, `VARCHAR(30)` | Sector location and lap operational regime. |

**Check Constraints:**
- `check_tel_speed_positive`: `speed_kmh >= 0.0`
- `check_tel_throttle_bounds`: `0.0 <= throttle_pct <= 100.0`
- `check_tel_gear_bounds`: `0 <= gear <= 8`

---

## 3. Physical Indexes and Execution Strategies

| Index Name | Table | Columns | Type / Condition | Analytical Justification |
|---|---|---|---|---|
| `idx_laps_driver_class` | `laps` | `(driver_id, lap_classification)` | B-Tree | Accelerates driver-specific clean flying lap joins and aggregations. |
| `idx_sectors_driver_lap` | `sectors` | `(driver_id, lap_number, sector)` | Composite B-Tree | Guarantees $O(\log N)$ joins between `laps` and `sectors`. |
| `idx_corners_corner_id` | `corners` | `(corner_id, driver_id, lap_number)` | Composite B-Tree | Optimizes track bend benchmarks and minimum apex speed extraction. |
| `idx_telemetry_driver_lap_dist` | `telemetry_features` | `(driver_id, lap_number, distance_m)` | Composite B-Tree | Essential for spatial windowing and distance-binned comparisons (executes in 0.1 ms). |
| `idx_telemetry_classification` | `telemetry_features` | `(lap_classification)` | Partial B-Tree (`WHERE lap_classification = 'COMPLETE_FLYING_LAP'`) | Reduces index footprint by 63.6%; indexes only the 26,371 clean flying lap rows. |
| `idx_telemetry_corner_apex` | `telemetry_features` | `(corner_id, is_corner_apex)` | Partial B-Tree (`WHERE corner_id > 0`) | Instantaneous apex telemetry extraction across the 16 circuit bends. |
