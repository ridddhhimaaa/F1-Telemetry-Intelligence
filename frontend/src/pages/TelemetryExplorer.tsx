import React, { useEffect, useState } from 'react';
import { api } from '../api';
import {
  TelemetrySlice,
  CornerPerformance,
  SpeedTrap,
  BrakingZone,
  DriverListItem,
} from '../types';
import { Activity, Gauge, Zap, AlertTriangle, Compass, Layers } from 'lucide-react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
} from 'recharts';

export const TelemetryExplorer: React.FC = () => {
  const [drivers, setDrivers] = useState<DriverListItem[]>([]);
  const [selectedDriver, setSelectedDriver] = useState<string>('VER');
  const [selectedLap, setSelectedLap] = useState<number>(4);
  const [telemetry, setTelemetry] = useState<TelemetrySlice | null>(null);
  const [corners, setCorners] = useState<CornerPerformance[]>([]);
  const [speedTraps, setSpeedTraps] = useState<SpeedTrap[]>([]);
  const [brakingZones, setBrakingZones] = useState<BrakingZone[]>([]);
  const [loading, setLoading] = useState(false);
  const [showThrottle, setShowThrottle] = useState(true);
  const [showBrake, setShowBrake] = useState(true);
  const [showSpeed, setShowSpeed] = useState(true);

  useEffect(() => {
    async function loadMeta() {
      try {
        const [drvList, crnData, stData, bzData] = await Promise.all([
          api.getDriversList(),
          api.getCorners(),
          api.getSpeedTraps(),
          api.getBrakingZones(),
        ]);
        setDrivers(drvList);
        setCorners(crnData);
        setSpeedTraps(stData);
        setBrakingZones(bzData);
      } catch (err) {
        console.error('Failed to load telemetry metadata', err);
      }
    }
    loadMeta();
  }, []);

  useEffect(() => {
    async function loadSlice() {
      try {
        setLoading(true);
        const data = await api.getTelemetrySlice(selectedDriver, selectedLap, 2);
        setTelemetry(data);
      } catch (err) {
        console.error('Failed to load telemetry slice', err);
      } finally {
        setLoading(false);
      }
    }
    loadSlice();
  }, [selectedDriver, selectedLap]);

  return (
    <div className="space-y-6">
      {/* Selector & Controls Bar */}
      <div className="carbon-panel rounded-xl p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold uppercase tracking-wider text-white flex items-center gap-2">
            <Activity className="w-5 h-5 text-[#ff1801]" />
            Circuit Telemetry & Kinematics Explorer
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Distance-indexed telemetry profiles across the 5,281-meter Yas Marina layout.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-400 font-mono">Driver:</span>
            <select
              value={selectedDriver}
              onChange={(e) => setSelectedDriver(e.target.value)}
              className="bg-[#1a212d] border border-[#263040] text-white text-xs font-mono rounded px-3 py-1.5 focus:outline-none focus:border-[#ff1801]"
            >
              {drivers.map((d) => (
                <option key={d.driver_id} value={d.driver_id}>
                  {d.driver_id} ({d.driver_name})
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-400 font-mono">Lap:</span>
            <select
              value={selectedLap}
              onChange={(e) => setSelectedLap(Number(e.target.value))}
              className="bg-[#1a212d] border border-[#263040] text-white text-xs font-mono rounded px-3 py-1.5 focus:outline-none focus:border-[#00f0ff]"
            >
              {[1, 2, 3, 4, 5].map((lap) => (
                <option key={lap} value={lap}>
                  Lap {lap} {lap >= 4 ? '(Clean Flying)' : lap <= 1 ? '(Start)' : '(VSC)'}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2 border-l border-[#263040] pl-3">
            <button
              onClick={() => setShowSpeed(!showSpeed)}
              className={`px-2.5 py-1 rounded text-[11px] font-mono border transition-all ${
                showSpeed ? 'bg-[#00f0ff]/20 text-[#00f0ff] border-[#00f0ff]/40 font-bold' : 'bg-[#181e2b] text-slate-400 border-[#263040]'
              }`}
            >
              Speed
            </button>
            <button
              onClick={() => setShowThrottle(!showThrottle)}
              className={`px-2.5 py-1 rounded text-[11px] font-mono border transition-all ${
                showThrottle ? 'bg-[#00e676]/20 text-[#00e676] border-[#00e676]/40 font-bold' : 'bg-[#181e2b] text-slate-400 border-[#263040]'
              }`}
            >
              Throttle
            </button>
            <button
              onClick={() => setShowBrake(!showBrake)}
              className={`px-2.5 py-1 rounded text-[11px] font-mono border transition-all ${
                showBrake ? 'bg-[#ff1801]/20 text-[#ff1801] border-[#ff1801]/40 font-bold' : 'bg-[#181e2b] text-slate-400 border-[#263040]'
              }`}
            >
              Brake
            </button>
          </div>
        </div>
      </div>

      {/* Main Telemetry Chart */}
      <div className="carbon-panel rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-[#263040] pb-3">
          <div className="flex items-center gap-2">
            <Gauge className="w-4 h-4 text-[#00f0ff]" />
            <span className="text-sm font-bold uppercase tracking-wider text-white">
              {selectedDriver} • Lap {selectedLap} Telemetry Trace
            </span>
            <span className="text-xs font-mono px-2 py-0.5 rounded bg-[#181e2b] text-slate-300 border border-[#263040]">
              {telemetry?.lap_classification || 'Loading...'}
            </span>
          </div>

          <span className="text-xs font-mono text-slate-400">
            {telemetry?.points.length || 0} Telemetry Samples (Downsampled 2x)
          </span>
        </div>

        {loading ? (
          <div className="h-80 flex items-center justify-center text-xs text-slate-400">
            <div className="flex items-center gap-3">
              <div className="w-5 h-5 border-2 border-[#00f0ff] border-t-transparent rounded-full animate-spin" />
              <span>Fetching telemetry trace...</span>
            </div>
          </div>
        ) : telemetry && telemetry.points.length > 0 ? (
          <div className="h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={telemetry.points} margin={{ top: 10, right: 30, left: 10, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e2634" />
                <XAxis
                  dataKey="distance_m"
                  stroke="#64748b"
                  tick={{ fill: '#94a3b8', fontSize: 11 }}
                  unit="m"
                />
                <YAxis
                  yAxisId="speed"
                  stroke="#64748b"
                  tick={{ fill: '#00f0ff', fontSize: 11 }}
                  unit=" km/h"
                  domain={[0, 350]}
                />
                <YAxis
                  yAxisId="percent"
                  orientation="right"
                  stroke="#64748b"
                  tick={{ fill: '#94a3b8', fontSize: 11 }}
                  unit="%"
                  domain={[0, 100]}
                />
                <Tooltip
                  contentStyle={{ backgroundColor: '#151a23', borderColor: '#263040', borderRadius: '8px' }}
                  itemStyle={{ fontSize: '12px' }}
                />
                <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '10px' }} />
                {showSpeed && (
                  <Line
                    yAxisId="speed"
                    type="monotone"
                    dataKey="speed_kmh"
                    name="Speed (km/h)"
                    stroke="#00f0ff"
                    dot={false}
                    strokeWidth={2}
                  />
                )}
                {showThrottle && (
                  <Line
                    yAxisId="percent"
                    type="monotone"
                    dataKey="throttle_pct"
                    name="Throttle (%)"
                    stroke="#00e676"
                    dot={false}
                    strokeWidth={1.5}
                  />
                )}
                {showBrake && (
                  <Line
                    yAxisId="percent"
                    type="stepAfter"
                    dataKey="is_braking"
                    name="Braking Active"
                    stroke="#ff1801"
                    dot={false}
                    strokeWidth={1.5}
                  />
                )}
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <div className="h-80 flex items-center justify-center text-xs text-slate-500">
            No telemetry points available for this selection.
          </div>
        )}
      </div>

      {/* Grid: Speed Traps & Heavy Braking Zones */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Speed Trap Standings */}
        <div className="carbon-panel rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-[#263040] pb-3">
            <div>
              <h3 className="text-sm font-bold uppercase tracking-wider text-white">Speed Trap Standings</h3>
              <p className="text-xs text-slate-400">Peak straight-line velocity observed on clean flying laps</p>
            </div>
            <Zap className="w-4 h-4 text-[#ffd700]" />
          </div>

          <div className="overflow-x-auto max-h-72 overflow-y-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="sticky top-0 bg-[#151a23]">
                <tr className="border-b border-[#263040] text-slate-400 text-[11px] uppercase">
                  <th className="py-2 px-3">Rank</th>
                  <th className="py-2 px-3">Driver</th>
                  <th className="py-2 px-3">Team</th>
                  <th className="py-2 px-3">Peak Lap</th>
                  <th className="py-2 px-3 text-right">Top Speed</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1e2634]">
                {speedTraps.map((st) => (
                  <tr key={st.driver_id} className="hover:bg-[#1a212d]">
                    <td className="py-2 px-3 text-[#ffd700] font-bold">P{st.speed_rank}</td>
                    <td className="py-2 px-3 text-white font-bold">{st.driver_id}</td>
                    <td className="py-2 px-3 text-slate-300 font-sans">{st.team}</td>
                    <td className="py-2 px-3 text-slate-400">Lap {st.peak_lap}</td>
                    <td className="py-2 px-3 text-right text-[#00f0ff] font-bold">{st.speed_trap_kmh} km/h</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Severe Braking Zones */}
        <div className="carbon-panel rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-[#263040] pb-3">
            <div>
              <h3 className="text-sm font-bold uppercase tracking-wider text-white">Severe Braking Zones</h3>
              <p className="text-xs text-slate-400">Circuit corners ranked by deceleration speed loss</p>
            </div>
            <AlertTriangle className="w-4 h-4 text-[#ff1801]" />
          </div>

          <div className="overflow-x-auto max-h-72 overflow-y-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="sticky top-0 bg-[#151a23]">
                <tr className="border-b border-[#263040] text-slate-400 text-[11px] uppercase">
                  <th className="py-2 px-3">Severity</th>
                  <th className="py-2 px-3">Corner</th>
                  <th className="py-2 px-3">Direction</th>
                  <th className="py-2 px-3">Entry Speed</th>
                  <th className="py-2 px-3">Apex Speed</th>
                  <th className="py-2 px-3 text-right">Speed Loss (Δ)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1e2634]">
                {brakingZones.slice(0, 10).map((bz) => (
                  <tr key={bz.corner_id} className="hover:bg-[#1a212d]">
                    <td className="py-2 px-3">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        bz.braking_severity_rank <= 3 ? 'bg-[#ff1801]/20 text-[#ff1801] border border-[#ff1801]/30' : 'text-slate-400'
                      }`}>
                        #{bz.braking_severity_rank}
                      </span>
                    </td>
                    <td className="py-2 px-3 text-white font-bold">Turn {bz.corner_id}</td>
                    <td className="py-2 px-3 text-slate-300">{bz.turn_direction}</td>
                    <td className="py-2 px-3 text-slate-300">{bz.avg_entry_speed_kmh} km/h</td>
                    <td className="py-2 px-3 text-[#00f0ff]">{bz.avg_apex_speed_kmh} km/h</td>
                    <td className="py-2 px-3 text-right text-[#ff1801] font-bold">-{bz.avg_speed_loss_kmh} km/h</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Corner Apex Dynamics Explorer */}
      <div className="carbon-panel rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-[#263040] pb-3">
          <div>
            <h3 className="text-sm font-bold uppercase tracking-wider text-white">Curvature Corner Apex Directory</h3>
            <p className="text-xs text-slate-400">Curvature-derived apex velocity, radius, and traversal statistics (20 corners)</p>
          </div>
          <span className="text-xs font-mono text-slate-400">1,469 Traversals</span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-5 gap-3">
          {corners.map((c) => (
            <div key={c.corner_id} className="p-3 bg-[#181e2b] rounded-lg border border-[#263040] space-y-1">
              <div className="flex items-center justify-between text-xs text-slate-400 font-mono">
                <span className="text-white font-bold">Turn {c.corner_id}</span>
                <span className="text-[10px] text-slate-500 uppercase">{c.turn_direction}</span>
              </div>
              <div className="text-lg font-bold font-mono text-[#00f0ff]">
                {c.avg_apex_speed_kmh} <span className="text-xs font-normal text-slate-400">km/h</span>
              </div>
              <div className="text-[10px] text-slate-400 truncate">
                Apex Leader: <span className="text-[#ffd700] font-bold">{c.fastest_driver}</span>
              </div>
              <div className="text-[10px] text-slate-500 truncate">
                R: {c.min_radius_m ? `${c.min_radius_m}m` : 'N/A'} • {c.total_traversals} reps
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
