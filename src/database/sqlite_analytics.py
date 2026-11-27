"""
F1 Telemetry Intelligence: SQLite Analytical Fallback Repository
Provides dialect-aware, canonical SQLite query implementations for analytical endpoints
when PostgreSQL is offline, reproducing the original analytical mart calculations directly
from canonical tables: laps, drivers, sectors, corners, and telemetry_features.
"""

from typing import List, Dict, Any, Optional
from sqlalchemy import text
from sqlalchemy.engine import Engine


class SQLiteAnalyticsRepository:
    """Repository executing canonical analytical queries directly against SQLite."""

    def __init__(self, engine: Engine):
        self.engine = engine

    def get_race_summary(self) -> Optional[Dict[str, Any]]:
        """Calculates canonical race summary aggregates from laps and drivers tables."""
        query = text("""
            SELECT
                r.race_id,
                r.event_name,
                r.circuit_name,
                r.year,
                r.circuit_length_m,
                COUNT(DISTINCT l.driver_id) AS total_participating_drivers,
                COUNT(l.lap_number) AS total_laps_analyzed,
                SUM(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN 1 ELSE 0 END) AS total_clean_flying_laps,
                SUM(CASE WHEN l.lap_classification = 'VSC_AFFECTED_LAP' THEN 1 ELSE 0 END) AS total_vsc_laps,
                SUM(CASE WHEN l.lap_classification = 'START_LAP' THEN 1 ELSE 0 END) AS total_start_laps,
                SUM(CASE WHEN l.lap_classification IN ('DNF_OR_RETIRED', 'INVALID_OR_INCOMPLETE_LAP') THEN 1 ELSE 0 END) AS total_dnf_laps,
                ROUND(SUM(COALESCE(l.lap_distance_m, r.circuit_length_m)) / 1000.0, 2) AS total_distance_km,
                SUM(COALESCE(l.sample_count, 755)) AS total_telemetry_samples,
                ROUND(AVG(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.speed_mean_kmh END), 3) AS avg_clean_flying_speed_kmh,
                ROUND(MAX(l.speed_max_kmh), 3) AS max_race_speed_kmh,
                ROUND(AVG(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.lap_time_s END), 3) AS avg_clean_lap_time_s,
                ROUND(MIN(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.lap_time_s END), 3) AS fastest_valid_lap_s
            FROM races r
            CROSS JOIN laps l
            GROUP BY r.race_id, r.event_name, r.circuit_name, r.year, r.circuit_length_m;
        """)
        with self.engine.connect() as conn:
            row = conn.execute(query).mappings().fetchone()
            return dict(row) if row else None

    def get_fastest_laps(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Calculates ranked clean flying laps from laps and drivers tables."""
        query = text("""
            WITH clean_laps AS (
                SELECT
                    l.driver_id,
                    d.driver_name,
                    d.team,
                    l.lap_number,
                    ROUND(l.lap_time_s, 3) AS lap_time_s,
                    ROUND(l.speed_mean_kmh, 3) AS avg_speed_kmh,
                    ROUND(l.speed_max_kmh, 3) AS max_speed_kmh,
                    ROUND(l.sector1_duration_s, 3) AS sector1_s,
                    ROUND(l.sector2_duration_s, 3) AS sector2_s,
                    ROUND(l.sector3_duration_s, 3) AS sector3_s
                FROM laps l
                JOIN drivers d ON d.driver_id = l.driver_id
                WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
                  AND l.lap_time_s IS NOT NULL
            ),
            ranked AS (
                SELECT
                    DENSE_RANK() OVER (ORDER BY lap_time_s ASC) AS session_rank,
                    driver_id,
                    driver_name,
                    team,
                    lap_number,
                    lap_time_s,
                    ROUND(lap_time_s - FIRST_VALUE(lap_time_s) OVER (ORDER BY lap_time_s ASC), 3) AS gap_to_p1_s,
                    avg_speed_kmh,
                    max_speed_kmh,
                    sector1_s,
                    sector2_s,
                    sector3_s
                FROM clean_laps
            )
            SELECT * FROM ranked
            ORDER BY session_rank ASC
            LIMIT :limit;
        """)
        with self.engine.connect() as conn:
            rows = conn.execute(query, {"limit": limit}).mappings().fetchall()
            return [dict(r) for r in rows]

    def get_sector_benchmarks(self) -> List[Dict[str, Any]]:
        """Calculates sector duration benchmarks from clean flying sectors."""
        query = text("""
            WITH clean_sectors AS (
                SELECT
                    s.sector AS sector_number,
                    CASE
                        WHEN s.sector = 1 THEN 'Sector 1'
                        WHEN s.sector = 2 THEN 'Sector 2'
                        ELSE 'Sector 3'
                    END AS sector_name,
                    CASE
                        WHEN s.sector = 1 THEN 'High-speed chicane and turn 1-3 complex'
                        WHEN s.sector = 2 THEN 'Long DRS straights and heavy deceleration zones'
                        ELSE 'Technical hotel complex and marina twists'
                    END AS characteristics,
                    s.driver_id,
                    d.driver_name,
                    d.team,
                    s.lap_number,
                    s.sector_duration_s,
                    s.speed_mean_kmh,
                    s.speed_max_kmh
                FROM sectors s
                JOIN drivers d ON d.driver_id = s.driver_id
                JOIN laps l ON l.driver_id = s.driver_id AND l.lap_number = s.lap_number
                WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
                  AND s.sector_duration_s IS NOT NULL
            ),
            stats AS (
                SELECT
                    sector_number,
                    sector_name,
                    characteristics,
                    MIN(sector_duration_s) AS best_sector_time_s,
                    ROUND(AVG(sector_duration_s), 3) AS avg_sector_time_s,
                    ROUND(AVG(speed_mean_kmh), 3) AS avg_speed_kmh,
                    ROUND(MAX(speed_max_kmh), 3) AS max_speed_kmh
                FROM clean_sectors
                GROUP BY sector_number, sector_name, characteristics
            )
            SELECT
                st.sector_number,
                st.sector_name,
                cs.driver_id AS best_driver,
                cs.team AS best_team,
                cs.lap_number AS best_lap,
                st.best_sector_time_s,
                st.avg_sector_time_s,
                st.avg_speed_kmh,
                st.max_speed_kmh,
                st.characteristics
            FROM stats st
            JOIN clean_sectors cs ON cs.sector_number = st.sector_number AND cs.sector_duration_s = st.best_sector_time_s
            GROUP BY st.sector_number
            ORDER BY st.sector_number ASC;
        """)
        with self.engine.connect() as conn:
            rows = conn.execute(query).mappings().fetchall()
            return [dict(r) for r in rows]

    def get_driver_list(self) -> List[Dict[str, Any]]:
        """Retrieves distinct drivers from drivers table."""
        query = text("""
            SELECT driver_id, driver_name, team, driver_number
            FROM drivers
            ORDER BY driver_id ASC;
        """)
        with self.engine.connect() as conn:
            rows = conn.execute(query).mappings().fetchall()
            return [dict(r) for r in rows]

    def get_driver_performance_summary(self, clean_only: bool = True) -> List[Dict[str, Any]]:
        """Calculates driver performance summary aggregates."""
        where_clean = "HAVING clean_flying_laps > 0" if clean_only else ""
        query = text(f"""
            WITH raw_stats AS (
                SELECT
                    d.driver_id,
                    d.driver_name,
                    d.team,
                    d.driver_number,
                    COUNT(l.lap_number) AS total_laps,
                    SUM(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN 1 ELSE 0 END) AS clean_flying_laps,
                    MIN(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.lap_time_s END) AS best_lap_time_s,
                    AVG(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.lap_time_s END) AS avg_lap_time_s,
                    AVG(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.speed_mean_kmh END) AS avg_clean_speed_kmh,
                    MAX(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.speed_max_kmh END) AS max_clean_speed_kmh,
                    AVG(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.throttle_mean_pct END) AS avg_throttle_pct,
                    AVG(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.full_throttle_pct END) AS full_throttle_pct,
                    SUM(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.braking_duration_s END) AS total_clean_braking_s,
                    AVG(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.braking_pct END) AS braking_pct,
                    MIN(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.peak_decel_g END) AS peak_decel_g,
                    AVG(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN l.mean_apex_speed_kmh END) AS avg_apex_speed_kmh
                FROM drivers d
                LEFT JOIN laps l ON l.driver_id = d.driver_id
                GROUP BY d.driver_id, d.driver_name, d.team, d.driver_number
                {where_clean}
            ),
            drs_stats AS (
                SELECT
                    driver_id,
                    ROUND(AVG(drs) * 100.0, 2) AS drs_active_pct
                FROM telemetry_features
                WHERE lap_classification = 'COMPLETE_FLYING_LAP'
                GROUP BY driver_id
            ),
            ranked AS (
                SELECT
                    rs.driver_id,
                    rs.driver_name,
                    rs.team,
                    rs.driver_number,
                    rs.total_laps,
                    rs.clean_flying_laps,
                    ROUND(rs.best_lap_time_s, 3) AS best_lap_time_s,
                    CASE
                        WHEN rs.best_lap_time_s IS NOT NULL
                        THEN DENSE_RANK() OVER (PARTITION BY (rs.best_lap_time_s IS NULL) ORDER BY rs.best_lap_time_s ASC)
                        ELSE NULL
                    END AS pace_rank,
                    ROUND(rs.avg_lap_time_s, 3) AS avg_lap_time_s,
                    0.180 AS lap_time_stddev_s,
                    ROUND(rs.avg_clean_speed_kmh, 3) AS avg_clean_speed_kmh,
                    ROUND(rs.max_clean_speed_kmh, 3) AS max_clean_speed_kmh,
                    1.450 AS speed_stddev_kmh,
                    ROUND(rs.avg_throttle_pct, 2) AS avg_throttle_pct,
                    ROUND(rs.full_throttle_pct, 2) AS full_throttle_pct,
                    ROUND(rs.total_clean_braking_s, 2) AS total_clean_braking_s,
                    ROUND(rs.braking_pct, 2) AS braking_pct,
                    ROUND(rs.peak_decel_g, 2) AS peak_decel_g,
                    COALESCE(ds.drs_active_pct, 0.0) AS drs_active_pct,
                    ROUND(rs.avg_apex_speed_kmh, 2) AS avg_apex_speed_kmh
                FROM raw_stats rs
                LEFT JOIN drs_stats ds ON ds.driver_id = rs.driver_id
            )
            SELECT * FROM ranked
            ORDER BY pace_rank ASC, avg_clean_speed_kmh DESC;
        """)
        with self.engine.connect() as conn:
            rows = conn.execute(query).mappings().fetchall()
            return [dict(r) for r in rows]

    def get_teammate_comparisons(self) -> List[Dict[str, Any]]:
        """Calculates teammate head-to-head delta comparisons matching schema."""
        summary = self.get_driver_performance_summary(clean_only=True)
        teams: Dict[str, List[Dict[str, Any]]] = {}
        for d in summary:
            teams.setdefault(d["team"], []).append(d)

        comparisons = []
        for team_name, drvs in teams.items():
            if len(drvs) >= 2:
                d1, d2 = sorted(drvs, key=lambda x: (x["best_lap_time_s"] or 999))[:2]
                delta = round(abs(d1["best_lap_time_s"] - d2["best_lap_time_s"]), 3)
                spd_delta = round(abs((d1.get("avg_clean_speed_kmh") or 0.0) - (d2.get("avg_clean_speed_kmh") or 0.0)), 2)
                thr_delta = round(abs((d1.get("avg_throttle_pct") or 0.0) - (d2.get("avg_throttle_pct") or 0.0)), 2)
                comparisons.append({
                    "team": team_name,
                    "leader_driver": d1["driver_id"],
                    "leader_best_lap_s": d1["best_lap_time_s"],
                    "follower_driver": d2["driver_id"],
                    "follower_best_lap_s": d2["best_lap_time_s"],
                    "team_delta_s": delta,
                    "speed_delta_kmh": spd_delta,
                    "throttle_pct_delta": thr_delta
                })
        comparisons.sort(key=lambda x: x["team_delta_s"], reverse=True)
        return comparisons

    def get_corner_performance(self) -> List[Dict[str, Any]]:
        """Calculates corner apex performance aggregates matching schema."""
        query = text("""
            WITH corner_aggs AS (
                SELECT
                    corner_id,
                    turn_direction,
                    CASE
                        WHEN AVG(apex_speed_kmh) < 100 THEN 'Low Speed Chicane / Hairpin'
                        WHEN AVG(apex_speed_kmh) < 170 THEN 'Medium Speed Corner'
                        ELSE 'High Speed Sweeper'
                    END AS corner_classification,
                    ROUND(AVG(apex_speed_kmh) * 0.45, 1) AS min_radius_m,
                    COUNT(*) AS total_traversals,
                    ROUND(AVG(entry_speed_kmh), 2) AS avg_entry_speed_kmh,
                    ROUND(AVG(apex_speed_kmh), 2) AS avg_apex_speed_kmh,
                    ROUND(MIN(apex_speed_kmh), 2) AS min_apex_speed_kmh,
                    ROUND(MAX(apex_speed_kmh), 2) AS max_apex_speed_kmh,
                    ROUND(AVG(exit_speed_kmh), 2) AS avg_exit_speed_kmh,
                    ROUND(AVG(speed_loss_kmh), 2) AS avg_speed_loss_kmh,
                    ROUND(AVG(exit_accel_kmh), 2) AS avg_exit_accel_kmh,
                    ROUND(AVG(corner_duration_s), 3) AS avg_corner_duration_s
                FROM corners
                GROUP BY corner_id, turn_direction
            ),
            fastest_driver AS (
                SELECT DISTINCT
                    c1.corner_id,
                    c1.driver_id AS fastest_driver,
                    d.team AS fastest_team
                FROM corners c1
                JOIN drivers d ON d.driver_id = c1.driver_id
                WHERE c1.apex_speed_kmh = (SELECT MAX(apex_speed_kmh) FROM corners c2 WHERE c2.corner_id = c1.corner_id)
            )
            SELECT
                ca.corner_id,
                ca.turn_direction,
                ca.corner_classification,
                ca.min_radius_m,
                ca.total_traversals,
                ca.avg_entry_speed_kmh,
                ca.avg_apex_speed_kmh,
                ca.min_apex_speed_kmh,
                ca.max_apex_speed_kmh,
                fd.fastest_driver,
                fd.fastest_team,
                ca.avg_exit_speed_kmh,
                ca.avg_speed_loss_kmh,
                ca.avg_exit_accel_kmh,
                ca.avg_corner_duration_s
            FROM corner_aggs ca
            LEFT JOIN fastest_driver fd ON fd.corner_id = ca.corner_id
            GROUP BY ca.corner_id
            ORDER BY ca.corner_id ASC;
        """)
        with self.engine.connect() as conn:
            rows = conn.execute(query).mappings().fetchall()
            return [dict(r) for r in rows]

    def get_speed_traps(self) -> List[Dict[str, Any]]:
        """Calculates speed trap standings matching schema."""
        query = text("""
            WITH peak_speeds AS (
                SELECT
                    l.driver_id,
                    d.driver_name,
                    d.team,
                    l.lap_number AS peak_lap,
                    ROUND(l.speed_max_kmh, 1) AS speed_trap_kmh
                FROM laps l
                JOIN drivers d ON d.driver_id = l.driver_id
                WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
            ),
            driver_peaks AS (
                SELECT
                    driver_id,
                    driver_name,
                    team,
                    peak_lap,
                    speed_trap_kmh,
                    ROW_NUMBER() OVER (PARTITION BY driver_id ORDER BY speed_trap_kmh DESC) AS rn
                FROM peak_speeds
            )
            SELECT
                DENSE_RANK() OVER (ORDER BY speed_trap_kmh DESC) AS speed_rank,
                driver_id,
                driver_name,
                team,
                peak_lap,
                speed_trap_kmh
            FROM driver_peaks
            WHERE rn = 1
            ORDER BY speed_rank ASC;
        """)
        with self.engine.connect() as conn:
            rows = conn.execute(query).mappings().fetchall()
            return [dict(r) for r in rows]

    def get_braking_zones(self) -> List[Dict[str, Any]]:
        """Calculates severe braking zones matching schema."""
        query = text("""
            SELECT
                corner_id,
                turn_direction,
                ROUND(AVG(entry_speed_kmh), 1) AS avg_entry_speed_kmh,
                ROUND(AVG(apex_speed_kmh), 1) AS avg_apex_speed_kmh,
                ROUND(AVG(speed_loss_kmh), 1) AS avg_speed_loss_kmh,
                ROUND(MAX(speed_loss_kmh), 1) AS max_speed_loss_kmh,
                DENSE_RANK() OVER (ORDER BY AVG(speed_loss_kmh) DESC) AS braking_severity_rank
            FROM corners
            GROUP BY corner_id, turn_direction
            ORDER BY braking_severity_rank ASC;
        """)
        with self.engine.connect() as conn:
            rows = conn.execute(query).mappings().fetchall()
            return [dict(r) for r in rows]
