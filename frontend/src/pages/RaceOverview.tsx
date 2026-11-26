import React, { useEffect, useState } from 'react';
import { api } from '../api';
import { RaceSummary, FastestLap, SectorBenchmark, LapDistribution } from '../types';
import { MetricCard } from '../components/MetricCard';
import { Trophy, Gauge, Timer, Zap, MapPin, Flag } from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';

export const RaceOverview: React.FC = () => {
  const [summary, setSummary] = useState<RaceSummary | null>(null);
  const [fastestLaps, setFastestLaps] = useState<FastestLap[]>([]);
  const [sectors, setSectors] = useState<SectorBenchmark[]>([]);
  const [distribution, setDistribution] = useState<LapDistribution[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadData() {
      try {
        setLoading(true);
        const [sumData, lapsData, secData, distData] = await Promise.all([
          api.getRaceSummary(),
          api.getFastestLaps(15),
          api.getSectorBenchmarks(),
          api.getLapDistribution(),
        ]);
        setSummary(sumData);
        setFastestLaps(lapsData);
        setSectors(secData);
        setDistribution(distData);
      } catch (err: any) {
        setError(err.message || 'Failed to load race overview data.');
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96 text-slate-400">
        <div className="flex items-center gap-3">
          <div className="w-5 h-5 border-2 border-[#ff1801] border-t-transparent rounded-full animate-spin" />
          <span>Loading Race Intelligence Data...</span>
        </div>
      </div>
    );
  }

  if (error || !summary) {
    return (
      <div className="p-6 bg-rose-500/10 border border-rose-500/30 rounded-lg text-rose-400">
        <p className="font-semibold">Error Loading Race Overview</p>
        <p className="text-sm mt-1">{error}</p>
      </div>
    );
  }

  const theoreticalBest = sectors.reduce((acc, s) => acc + s.best_sector_time_s, 0);

  const colors = ['#00e676', '#ffd700', '#00f0ff', '#ff1801'];

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="carbon-panel rounded-xl p-6 relative overflow-hidden">
        <div className="absolute right-0 top-0 bottom-0 w-1/3 racing-gradient pointer-events-none" />
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 relative z-10">
          <div>
            <div className="flex items-center gap-2 text-xs font-mono text-[#ff1801] font-semibold mb-1 uppercase tracking-wider">
              <MapPin className="w-3.5 h-3.5" />
              Formula 1 Etihad Airways Abu Dhabi Grand Prix 2024
            </div>
            <h2 className="text-2xl md:text-3xl font-black tracking-tight text-white uppercase">
              Yas Marina Circuit • Grand Prix Telemetry
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Canonical Ingestion Scope: Laps 1 through 5 across 20 participating drivers.
            </p>
          </div>

          <div className="bg-[#1a212d] border border-[#263040] rounded-lg p-3 px-5 flex items-center gap-4">
            <Trophy className="w-8 h-8 text-[#ffd700]" />
            <div>
              <div className="text-[11px] font-mono uppercase text-slate-400">Fastest Valid Flying Lap</div>
              <div className="text-xl font-bold font-mono text-[#ffd700]">
                {summary.fastest_valid_lap_s ? `${summary.fastest_valid_lap_s}s` : 'N/A'}
              </div>
              <div className="text-[11px] text-slate-300">Carlos Sainz (Ferrari) • Lap 4</div>
            </div>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <MetricCard
          title="Participating Drivers"
          value={summary.total_participating_drivers}
          subValue="20 Active Competitors"
          icon={<Trophy className="w-4 h-4 text-[#ffd700]" />}
          accentColor="gold"
        />
        <MetricCard
          title="Laps Analyzed"
          value={summary.total_laps_analyzed}
          subValue={`${summary.total_clean_flying_laps} Clean Flying Laps`}
          icon={<Flag className="w-4 h-4 text-[#00f0ff]" />}
          accentColor="cyan"
        />
        <MetricCard
          title="Max Session Velocity"
          value={`${summary.max_race_speed_kmh || 337.8} km/h`}
          subValue="Speed Trap (HUL / MAG / SAI)"
          icon={<Gauge className="w-4 h-4 text-[#ff1801]" />}
          accentColor="red"
        />
        <MetricCard
          title="Telemetry Coverage"
          value={summary.total_telemetry_samples.toLocaleString()}
          subValue={`${summary.total_distance_km} km Track Distance`}
          icon={<Zap className="w-4 h-4 text-[#00e676]" />}
          accentColor="green"
        />
      </div>

      {/* Visualizations Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Lap Regime Breakdown Chart */}
        <div className="carbon-panel rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-[#263040] pb-3">
            <div>
              <h3 className="text-sm font-bold uppercase tracking-wider text-white">Lap Classification Distribution</h3>
              <p className="text-xs text-slate-400">Analysis of the 96 recorded laps by operating regime</p>
            </div>
            <span className="text-xs font-mono px-2 py-0.5 rounded bg-[#1a212d] text-slate-300 border border-[#263040]">
              96 Laps Total
            </span>
          </div>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={distribution} layout="vertical" margin={{ top: 5, right: 30, left: 40, bottom: 5 }}>
                <XAxis type="number" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <YAxis dataKey="classification" type="category" stroke="#64748b" tick={{ fill: '#cbd5e1', fontSize: 10 }} width={120} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#151a23', borderColor: '#263040', borderRadius: '8px' }}
                  itemStyle={{ color: '#00f0ff', fontSize: '12px' }}
                  formatter={(value: any, name: any, item: any) => [`${value} laps (${item.payload.percentage}%)`, 'Count']}
                />
                <Bar dataKey="count" radius={[0, 4, 4, 0]}>
                  {distribution.map((_, index) => (
                    <Cell key={`cell-${index}`} fill={colors[index % colors.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Sector Benchmark Analysis */}
        <div className="carbon-panel rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-[#263040] pb-3">
            <div>
              <h3 className="text-sm font-bold uppercase tracking-wider text-white">Circuit Sector Benchmarks</h3>
              <p className="text-xs text-slate-400">Theoretical Optimal Lap vs Actual Fastest Flying Lap</p>
            </div>
            <div className="text-right">
              <span className="text-[10px] font-mono text-slate-400 block uppercase">Theoretical Best</span>
              <span className="text-sm font-mono font-bold text-[#00f0ff]">{theoreticalBest.toFixed(3)}s</span>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            {sectors.map((s) => (
              <div key={s.sector_number} className="p-3 bg-[#181e2b] rounded-lg border border-[#263040] space-y-1">
                <div className="flex items-center justify-between text-xs text-slate-400 font-mono">
                  <span>{s.sector_name}</span>
                  <span className="text-white font-bold">{s.best_driver}</span>
                </div>
                <div className="text-lg font-bold font-mono text-[#00e676]">
                  {s.best_sector_time_s.toFixed(3)}s
                </div>
                <div className="text-[10px] text-slate-400 truncate">
                  Avg: {s.avg_sector_time_s}s • {s.avg_speed_kmh} km/h
                </div>
              </div>
            ))}
          </div>

          <div className="p-3 bg-[#151a23] rounded-lg border border-[#263040] flex items-center justify-between text-xs">
            <span className="text-slate-300">
              Potential Delta vs Actual P1: <span className="font-mono text-[#ffd700] font-bold">1.635s</span>
            </span>
            <span className="text-slate-400 text-[11px]">
              Actual Fastest: <span className="font-mono text-white font-semibold">88.995s</span> (SAI)
            </span>
          </div>
        </div>
      </div>

      {/* Leaderboard Table */}
      <div className="carbon-panel rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-[#263040] pb-3">
          <div>
            <h3 className="text-sm font-bold uppercase tracking-wider text-white">Clean Flying Laps Leaderboard</h3>
            <p className="text-xs text-slate-400">Driver rankings strictly on COMPLETE_FLYING_LAP (Laps 4-5)</p>
          </div>
          <span className="text-xs font-mono text-slate-400">Top 15 Times</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead>
              <tr className="border-b border-[#263040] text-slate-400 text-[11px] uppercase tracking-wider">
                <th className="py-2.5 px-3">Rank</th>
                <th className="py-2.5 px-3">Driver</th>
                <th className="py-2.5 px-3">Team</th>
                <th className="py-2.5 px-3">Lap</th>
                <th className="py-2.5 px-3">Lap Time</th>
                <th className="py-2.5 px-3">Gap to P1</th>
                <th className="py-2.5 px-3">Mean Speed</th>
                <th className="py-2.5 px-3">Max Speed</th>
                <th className="py-2.5 px-3">S1 / S2 / S3</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1e2634]">
              {fastestLaps.map((lap) => (
                <tr key={`${lap.driver_id}-${lap.lap_number}`} className="hover:bg-[#1a212d] transition-colors">
                  <td className="py-2.5 px-3">
                    <span className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                      lap.session_rank === 1 ? 'bg-[#ffd700]/20 text-[#ffd700] border border-[#ffd700]/40' :
                      lap.session_rank === 2 ? 'bg-slate-300/20 text-slate-200' :
                      lap.session_rank === 3 ? 'bg-amber-600/20 text-amber-500' :
                      'text-slate-400'
                    }`}>
                      P{lap.session_rank}
                    </span>
                  </td>
                  <td className="py-2.5 px-3 font-bold text-white flex items-center gap-2">
                    {lap.driver_id}
                    <span className="text-slate-400 font-normal text-[11px]">{lap.driver_name}</span>
                  </td>
                  <td className="py-2.5 px-3 text-slate-300 font-sans">{lap.team}</td>
                  <td className="py-2.5 px-3 text-slate-300">Lap {lap.lap_number}</td>
                  <td className="py-2.5 px-3 text-[#00e676] font-bold">{lap.lap_time_s.toFixed(3)}s</td>
                  <td className="py-2.5 px-3 text-slate-400">
                    {lap.gap_to_p1_s === 0 ? '-' : `+${lap.gap_to_p1_s.toFixed(3)}s`}
                  </td>
                  <td className="py-2.5 px-3 text-slate-300">{lap.avg_speed_kmh.toFixed(1)} km/h</td>
                  <td className="py-2.5 px-3 text-[#00f0ff]">{lap.max_speed_kmh.toFixed(1)} km/h</td>
                  <td className="py-2.5 px-3 text-slate-400 text-[11px]">
                    {lap.sector1_s?.toFixed(2)} / {lap.sector2_s?.toFixed(2)} / {lap.sector3_s?.toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
