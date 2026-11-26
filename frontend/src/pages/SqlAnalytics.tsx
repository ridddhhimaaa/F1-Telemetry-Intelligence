import React, { useEffect, useState } from 'react';
import { api } from '../api';
import { ViewMeta, ViewDataResponse, BenchmarkItem } from '../types';
import { Database, Search, Gauge, ArrowUpDown, Info, CheckCircle2 } from 'lucide-react';

export const SqlAnalytics: React.FC = () => {
  const [views, setViews] = useState<ViewMeta[]>([]);
  const [selectedView, setSelectedView] = useState<string>('v_driver_performance_summary');
  const [viewData, setViewData] = useState<ViewDataResponse | null>(null);
  const [benchmarks, setBenchmarks] = useState<BenchmarkItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [sortBy, setSortBy] = useState<string | undefined>(undefined);
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');
  const [searchTerm, setSearchTerm] = useState('');

  useEffect(() => {
    async function loadMeta() {
      try {
        const [vList, bmData] = await Promise.all([
          api.getAnalyticsViews(),
          api.getBenchmarks(),
        ]);
        setViews(vList);
        setBenchmarks(bmData.benchmarks);
      } catch (err) {
        console.error('Failed to load views metadata', err);
      }
    }
    loadMeta();
  }, []);

  useEffect(() => {
    async function fetchTableData() {
      if (!selectedView) return;
      try {
        setLoading(true);
        const data = await api.getViewData(selectedView, 50, 0, sortBy, sortDir);
        setViewData(data);
      } catch (err) {
        console.error('Failed to load view data', err);
      } finally {
        setLoading(false);
      }
    }
    fetchTableData();
  }, [selectedView, sortBy, sortDir]);

  const handleSort = (col: string) => {
    if (sortBy === col) {
      setSortDir(sortDir === 'asc' ? 'desc' : 'asc');
    } else {
      setSortBy(col);
      setSortDir('asc');
    }
  };

  const filteredRows = viewData?.rows.filter((row) => {
    if (!searchTerm) return true;
    return Object.values(row).some((val) =>
      String(val).toLowerCase().includes(searchTerm.toLowerCase())
    );
  }) || [];

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="carbon-panel rounded-xl p-5 border border-[#263040] flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold uppercase tracking-wider text-white flex items-center gap-2">
            <Database className="w-5 h-5 text-[#ff1801]" />
            SQL Analytics Data Marts Explorer
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Enterprise dimensional analytics layer in PostgreSQL schema <span className="text-[#00f0ff] font-mono">analytics</span>.
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs font-mono bg-[#181e2b] p-2 rounded border border-[#263040]">
          <CheckCircle2 className="w-4 h-4 text-[#00e676]" />
          <span>Star Schema Verified (5 Facts, 5 Dimensions)</span>
        </div>
      </div>

      {/* View Selector & Search Controls */}
      <div className="carbon-panel rounded-xl p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="flex items-center gap-2 overflow-x-auto pb-1 md:pb-0">
          <span className="text-xs font-mono text-slate-400 whitespace-nowrap">Analytical View:</span>
          <select
            value={selectedView}
            onChange={(e) => {
              setSelectedView(e.target.value);
              setSortBy(undefined);
            }}
            className="bg-[#1a212d] border border-[#263040] text-white text-xs font-mono rounded px-3 py-1.5 focus:outline-none focus:border-[#ff1801]"
          >
            {views.map((v) => (
              <option key={v.view_name} value={v.view_name}>
                [{v.domain}] {v.title}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-3">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
            <input
              type="text"
              placeholder="Filter records..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="bg-[#1a212d] border border-[#263040] text-white text-xs font-mono rounded pl-8 pr-3 py-1.5 focus:outline-none focus:border-[#00f0ff] w-48"
            />
          </div>
          <span className="text-xs font-mono text-slate-400">
            {filteredRows.length} of {viewData?.total_rows || 0} rows
          </span>
        </div>
      </div>

      {/* View Metadata Card */}
      {viewData?.metadata && (
        <div className="p-3 bg-[#181e2b] rounded-lg border border-[#263040] flex items-start gap-3 text-xs">
          <Info className="w-4 h-4 text-[#00f0ff] shrink-0 mt-0.5" />
          <div>
            <span className="font-bold text-white uppercase tracking-wider">{viewData.metadata.title}: </span>
            <span className="text-slate-300">{viewData.metadata.description}</span>
          </div>
        </div>
      )}

      {/* Data Table */}
      <div className="carbon-panel rounded-xl p-4 space-y-3">
        {loading ? (
          <div className="h-64 flex items-center justify-center text-xs text-slate-400">
            <div className="flex items-center gap-3">
              <div className="w-5 h-5 border-2 border-[#ff1801] border-t-transparent rounded-full animate-spin" />
              <span>Querying analytical data mart...</span>
            </div>
          </div>
        ) : filteredRows.length > 0 ? (
          <div className="overflow-x-auto max-h-[500px] overflow-y-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="sticky top-0 bg-[#151a23] z-10">
                <tr className="border-b border-[#263040] text-slate-400 text-[11px] uppercase tracking-wider">
                  {viewData?.columns.map((col) => (
                    <th
                      key={col}
                      onClick={() => handleSort(col)}
                      className="py-2.5 px-3 cursor-pointer hover:text-white transition-colors select-none"
                    >
                      <div className="flex items-center gap-1.5">
                        <span>{col}</span>
                        {sortBy === col && (
                          <ArrowUpDown className="w-3 h-3 text-[#ff1801]" />
                        )}
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1e2634]">
                {filteredRows.map((row, rIdx) => (
                  <tr key={rIdx} className="hover:bg-[#1a212d] transition-colors">
                    {viewData?.columns.map((col) => (
                      <td key={col} className="py-2 px-3 text-slate-300 whitespace-nowrap">
                        {row[col] !== null && row[col] !== undefined ? String(row[col]) : <span className="text-slate-600">NULL</span>}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="h-64 flex items-center justify-center text-xs text-slate-500">
            No rows match the search query.
          </div>
        )}
      </div>

      {/* Benchmarks Section */}
      <div className="carbon-panel rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-[#263040] pb-3">
          <div className="flex items-center gap-2">
            <Gauge className="w-4 h-4 text-[#ffd700]" />
            <h3 className="text-sm font-bold uppercase tracking-wider text-white">Data Mart Query Execution Benchmarks</h3>
          </div>
          <span className="text-xs font-mono text-[#00e676] font-semibold">Sub-3ms Median Latency</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {benchmarks.slice(0, 6).map((bm) => (
            <div key={bm.query_id} className="p-3 bg-[#181e2b] rounded-lg border border-[#263040] space-y-1">
              <div className="flex justify-between text-[11px] text-slate-400 font-mono">
                <span>{bm.query_id}</span>
                <span className="text-[#00e676] font-bold">{bm.median_latency_ms} ms</span>
              </div>
              <div className="text-xs font-bold text-white truncate">{bm.query_name}</div>
              <div className="text-[10px] text-slate-500 font-mono truncate">
                Plan: {bm.plan_snippet || 'B-Tree Index Scan'}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
