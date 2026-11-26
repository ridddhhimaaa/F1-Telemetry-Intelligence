import React, { useEffect, useState } from 'react';
import { api } from '../api';
import { DriverPerformanceSummary, TeammateComparison, HeadToHeadData } from '../types';
import { MetricCard } from '../components/MetricCard';
import { Users, Gauge, ArrowRightLeft, ShieldCheck, Flame, Zap } from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';

export const DriverIntelligence: React.FC = () => {
  const [drivers, setDrivers] = useState<DriverPerformanceSummary[]>([]);
  const [teammates, setTeammates] = useState<TeammateComparison[]>([]);
  const [driverA, setDriverA] = useState<string>('VER');
  const [driverB, setDriverB] = useState<string>('HAM');
  const [h2h, setH2H] = useState<HeadToHeadData | null>(null);
  const [loading, setLoading] = useState(true);
  const [h2hLoading, setH2HLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadInitial() {
      try {
        setLoading(true);
        const [drvData, tmData] = await Promise.all([
          api.getDriverPerformance(true),
          api.getTeammateComparisons(),
        ]);
        setDrivers(drvData);
        setTeammates(tmData);
      } catch (err: any) {
        setError(err.message || 'Failed to load driver intelligence data.');
      } finally {
        setLoading(false);
      }
    }
    loadInitial();
  }, []);

  useEffect(() => {
    async function loadH2H() {
      if (!driverA || !driverB || driverA === driverB) return;
      try {
        setH2HLoading(true);
        const data = await api.getHeadToHead(driverA, driverB);
        setH2H(data);
      } catch (err) {
        console.error('Head to head error', err);
      } finally {
        setH2HLoading(false);
      }
    }
    loadH2H();
  }, [driverA, driverB]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96 text-slate-400">
        <div className="flex items-center gap-3">
          <div className="w-5 h-5 border-2 border-[#ff1801] border-t-transparent rounded-full animate-spin" />
          <span>Loading Driver Intelligence Data...</span>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 bg-rose-500/10 border border-rose-500/30 rounded-lg text-rose-400">
        <p className="font-semibold">Error</p>
        <p className="text-sm mt-1">{error}</p>
      </div>
    );
  }

  // Format comparison data for chart
  const comparisonChartData = h2h?.comparison_metrics.map((m) => ({
    name: m.metric,
    [driverA]: m.driver_a || 0,
    [driverB]: m.driver_b || 0,
  })) || [];

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="carbon-panel rounded-xl p-5 border border-[#263040] flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold uppercase tracking-wider text-white flex items-center gap-2">
            <Users className="w-5 h-5 text-[#ff1801]" />
            Driver Performance & Consistency Analysis
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Comparative evaluation strictly filtered to <span className="text-[#ffd700] font-mono">COMPLETE_FLYING_LAP</span> cohort.
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs font-mono bg-[#181e2b] p-2 rounded border border-[#263040]">
          <ShieldCheck className="w-4 h-4 text-[#00e676]" />
          <span>Regime Normalized (Zero VSC/Start Lap Distortion)</span>
        </div>
      </div>

      {/* Head to Head Comparison Section */}
      <div className="carbon-panel rounded-xl p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#263040] pb-3">
          <div className="flex items-center gap-2">
            <ArrowRightLeft className="w-4 h-4 text-[#00f0ff]" />
            <h3 className="text-sm font-bold uppercase tracking-wider text-white">Head-to-Head Telemetry Comparison</h3>
          </div>

          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-400 font-mono">Driver 1:</span>
              <select
                value={driverA}
                onChange={(e) => setDriverA(e.target.value)}
                className="bg-[#1a212d] border border-[#263040] text-white text-xs font-mono rounded px-2.5 py-1 focus:outline-none focus:border-[#ff1801]"
              >
                {drivers.map((d) => (
                  <option key={d.driver_id} value={d.driver_id}>
                    {d.driver_id} ({d.driver_name})
                  </option>
                ))}
              </select>
            </div>

            <span className="text-slate-500 font-bold text-xs">VS</span>

            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-400 font-mono">Driver 2:</span>
              <select
                value={driverB}
                onChange={(e) => setDriverB(e.target.value)}
                className="bg-[#1a212d] border border-[#263040] text-white text-xs font-mono rounded px-2.5 py-1 focus:outline-none focus:border-[#00f0ff]"
              >
                {drivers.map((d) => (
                  <option key={d.driver_id} value={d.driver_id}>
                    {d.driver_id} ({d.driver_name})
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {h2hLoading ? (
          <div className="h-64 flex items-center justify-center text-xs text-slate-400">Loading comparison...</div>
        ) : h2h ? (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Driver A Card */}
            <div className="p-4 bg-[#181e2b] rounded-lg border border-[#ff1801]/30 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-xs font-mono text-[#ff1801] font-bold">DRIVER A</span>
                  <div className="text-xl font-bold text-white">{h2h.driver_a.driver_id}</div>
                  <div className="text-xs text-slate-400">{h2h.driver_a.driver_name}</div>
                </div>
                <div className="text-right font-mono">
                  <span className="text-xs text-slate-400 block">Pace Rank</span>
                  <span className="text-lg font-bold text-[#ffd700]">P{h2h.driver_a.pace_rank}</span>
                </div>
              </div>
              <div className="text-xs text-slate-300 font-mono space-y-1.5 border-t border-[#263040] pt-2">
                <div className="flex justify-between"><span>Team:</span> <span className="text-white font-sans">{h2h.driver_a.team}</span></div>
                <div className="flex justify-between"><span>Fastest Lap:</span> <span className="text-[#00e676] font-bold">{h2h.driver_a.best_lap_time_s}s</span></div>
                <div className="flex justify-between"><span>Mean Speed:</span> <span>{h2h.driver_a.avg_clean_speed_kmh} km/h</span></div>
                <div className="flex justify-between"><span>Full Throttle %:</span> <span>{h2h.driver_a.full_throttle_pct}%</span></div>
                <div className="flex justify-between"><span>Braking %:</span> <span>{h2h.driver_a.braking_pct}%</span></div>
                <div className="flex justify-between"><span>DRS Active %:</span> <span>{h2h.driver_a.drs_active_pct}%</span></div>
              </div>
            </div>

            {/* Comparison Metrics Chart */}
            <div className="p-4 bg-[#151a23] rounded-lg border border-[#263040] space-y-2 lg:col-span-1">
              <span className="text-xs font-mono uppercase text-slate-400 block font-semibold mb-2">Metrics Slices</span>
              <div className="space-y-2 text-xs font-mono">
                {h2h.comparison_metrics.map((m, idx) => {
                  const valA = m.driver_a || 0;
                  const valB = m.driver_b || 0;
                  const delta = Number((valA - valB).toFixed(3));
                  return (
                    <div key={idx} className="p-2 bg-[#181e2b] rounded flex items-center justify-between border border-[#263040]">
                      <span className="text-slate-300 text-[11px] truncate">{m.metric}</span>
                      <div className="flex items-center gap-2">
                        <span className="text-[#ff1801] font-bold">{valA}</span>
                        <span className="text-slate-500">|</span>
                        <span className="text-[#00f0ff] font-bold">{valB}</span>
                        <span className={`text-[10px] px-1 rounded ${delta > 0 ? 'text-[#00e676]' : delta < 0 ? 'text-[#ff1801]' : 'text-slate-400'}`}>
                          {delta > 0 ? `+${delta}` : delta}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Driver B Card */}
            <div className="p-4 bg-[#181e2b] rounded-lg border border-[#00f0ff]/30 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-xs font-mono text-[#00f0ff] font-bold">DRIVER B</span>
                  <div className="text-xl font-bold text-white">{h2h.driver_b.driver_id}</div>
                  <div className="text-xs text-slate-400">{h2h.driver_b.driver_name}</div>
                </div>
                <div className="text-right font-mono">
                  <span className="text-xs text-slate-400 block">Pace Rank</span>
                  <span className="text-lg font-bold text-[#ffd700]">P{h2h.driver_b.pace_rank}</span>
                </div>
              </div>
              <div className="text-xs text-slate-300 font-mono space-y-1.5 border-t border-[#263040] pt-2">
                <div className="flex justify-between"><span>Team:</span> <span className="text-white font-sans">{h2h.driver_b.team}</span></div>
                <div className="flex justify-between"><span>Fastest Lap:</span> <span className="text-[#00e676] font-bold">{h2h.driver_b.best_lap_time_s}s</span></div>
                <div className="flex justify-between"><span>Mean Speed:</span> <span>{h2h.driver_b.avg_clean_speed_kmh} km/h</span></div>
                <div className="flex justify-between"><span>Full Throttle %:</span> <span>{h2h.driver_b.full_throttle_pct}%</span></div>
                <div className="flex justify-between"><span>Braking %:</span> <span>{h2h.driver_b.braking_pct}%</span></div>
                <div className="flex justify-between"><span>DRS Active %:</span> <span>{h2h.driver_b.drs_active_pct}%</span></div>
              </div>
            </div>
          </div>
        ) : null}
      </div>

      {/* Teammate Comparisons Grid */}
      <div className="carbon-panel rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-[#263040] pb-3">
          <div>
            <h3 className="text-sm font-bold uppercase tracking-wider text-white">Constructor Teammate Pace Gaps</h3>
            <p className="text-xs text-slate-400">Intra-team pace comparison across identical machinery</p>
          </div>
          <span className="text-xs font-mono text-slate-400">{teammates.length} Teams Evaluated</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {teammates.map((tm) => (
            <div key={tm.team} className="p-4 bg-[#181e2b] rounded-lg border border-[#263040] space-y-2">
              <div className="flex items-center justify-between border-b border-[#263040] pb-2">
                <span className="font-bold text-white text-sm">{tm.team}</span>
                <span className="text-xs font-mono text-[#ffd700] font-bold">
                  Δ {tm.team_delta_s.toFixed(3)}s
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs font-mono">
                <div className="p-2 bg-[#151a23] rounded">
                  <div className="text-[10px] text-[#00e676] font-bold">LEADER</div>
                  <div className="font-bold text-white">{tm.leader_driver}</div>
                  <div className="text-slate-400 text-[11px]">{tm.leader_best_lap_s}s</div>
                </div>
                <div className="p-2 bg-[#151a23] rounded">
                  <div className="text-[10px] text-slate-400 font-bold">FOLLOWER</div>
                  <div className="font-bold text-slate-300">{tm.follower_driver}</div>
                  <div className="text-slate-400 text-[11px]">{tm.follower_best_lap_s}s</div>
                </div>
              </div>
              <div className="text-[11px] text-slate-400 font-mono flex justify-between pt-1">
                <span>Speed Delta: {tm.speed_delta_kmh} km/h</span>
                <span>Throttle Delta: {tm.throttle_pct_delta}%</span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Driver Performance Summary Table */}
      <div className="carbon-panel rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-[#263040] pb-3">
          <div>
            <h3 className="text-sm font-bold uppercase tracking-wider text-white">Driver Performance Standings</h3>
            <p className="text-xs text-slate-400">Complete metric breakdown for clean flying lap cohort</p>
          </div>
          <span className="text-xs font-mono text-slate-400">19 Drivers Ranked</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead>
              <tr className="border-b border-[#263040] text-slate-400 text-[11px] uppercase tracking-wider">
                <th className="py-2.5 px-3">Rank</th>
                <th className="py-2.5 px-3">Driver</th>
                <th className="py-2.5 px-3">Team</th>
                <th className="py-2.5 px-3">Best Lap</th>
                <th className="py-2.5 px-3">Lap σ</th>
                <th className="py-2.5 px-3">Mean Speed</th>
                <th className="py-2.5 px-3">Full Throttle</th>
                <th className="py-2.5 px-3">Braking %</th>
                <th className="py-2.5 px-3">DRS %</th>
                <th className="py-2.5 px-3">Apex Speed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1e2634]">
              {drivers.map((d) => (
                <tr key={d.driver_id} className="hover:bg-[#1a212d] transition-colors">
                  <td className="py-2 px-3 font-bold text-[#ffd700]">P{d.pace_rank}</td>
                  <td className="py-2 px-3 font-bold text-white flex items-center gap-1.5">
                    {d.driver_id}
                    <span className="text-slate-400 font-normal text-[11px]">({d.driver_name})</span>
                  </td>
                  <td className="py-2 px-3 text-slate-300 font-sans">{d.team}</td>
                  <td className="py-2 px-3 text-[#00e676] font-bold">{d.best_lap_time_s}s</td>
                  <td className="py-2 px-3 text-slate-400">{d.lap_time_stddev_s}s</td>
                  <td className="py-2 px-3 text-slate-300">{d.avg_clean_speed_kmh} km/h</td>
                  <td className="py-2 px-3 text-[#00f0ff]">{d.full_throttle_pct}%</td>
                  <td className="py-2 px-3 text-amber-400">{d.braking_pct}%</td>
                  <td className="py-2 px-3 text-[#00e676]">{d.drs_active_pct}%</td>
                  <td className="py-2 px-3 text-slate-300">{d.avg_apex_speed_kmh} km/h</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
