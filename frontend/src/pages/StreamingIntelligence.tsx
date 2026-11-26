import React, { useEffect, useState } from 'react';
import { api } from '../api';
import { StreamingOverview, StreamingDriverDistribution } from '../types';
import { MetricCard } from '../components/MetricCard';
import { Radio, Activity, RefreshCw, AlertTriangle, ShieldCheck, Cpu, HardDrive } from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Cell,
} from 'recharts';

export const StreamingIntelligence: React.FC = () => {
  const [overview, setOverview] = useState<StreamingOverview | null>(null);
  const [distribution, setDistribution] = useState<StreamingDriverDistribution[]>([]);
  const [batchHistory, setBatchHistory] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      try {
        setLoading(true);
        const [ovData, distData, batchData] = await Promise.all([
          api.getStreamingOverview(),
          api.getStreamingDriverDistribution(),
          api.getBatchHistory(20),
        ]);
        setOverview(ovData);
        setDistribution(distData);
        setBatchHistory(batchData);
      } catch (err) {
        console.error('Failed to load streaming intelligence', err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  if (loading || !overview) {
    return (
      <div className="flex items-center justify-center h-96 text-slate-400">
        <div className="flex items-center gap-3">
          <div className="w-5 h-5 border-2 border-[#ff1801] border-t-transparent rounded-full animate-spin" />
          <span>Connecting to Kafka KRaft & Spark Streaming Pipeline...</span>
        </div>
      </div>
    );
  }

  const primaryPipeline = overview.pipeline_health[0] || {
    query_name: 'f1-telemetry-consumer',
    total_batches_processed: 0,
    successful_batches: 0,
    total_records_received: 0,
    total_records_inserted: 0,
    total_duplicate_records_filtered: 0,
    global_duplicate_rate_pct: 0,
    avg_batch_duration_ms: 0,
  };

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="carbon-panel rounded-xl p-5 border border-[#263040] flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold uppercase tracking-wider text-white flex items-center gap-2">
            <Radio className="w-5 h-5 text-[#ff1801]" />
            Kafka & Spark Structured Streaming Infrastructure
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Real-time event streaming pipeline: Kafka KRaft Broker &rarr; Spark Structured Streaming &rarr; PostgreSQL Sink
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span className="px-3 py-1 rounded bg-[#00e676]/10 text-[#00e676] text-xs font-mono border border-[#00e676]/30 flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-[#00e676] animate-pulse" />
            KRaft Cluster: {overview.kafka_broker.status}
          </span>
          <span className="px-3 py-1 rounded bg-[#00f0ff]/10 text-[#00f0ff] text-xs font-mono border border-[#00f0ff]/30">
            {overview.kafka_broker.topic} (4 Partitions)
          </span>
        </div>
      </div>

      {/* Historical Telemetry Replay Distinction Notice */}
      <div className="rounded-lg p-3 bg-amber-500/10 border border-amber-500/30 flex items-start gap-3">
        <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
        <div className="text-xs text-amber-200/90 leading-relaxed">
          <span className="font-semibold text-amber-300">Historical Telemetry Replay Mode: </span>
          This streaming dashboard is reading from a deterministic, idempotent replay pipeline of historical 2024 Abu Dhabi Grand Prix telemetry. 
          Event timestamps and record counts reflect real-time micro-batch processing through the Apache Kafka broker and Spark Streaming consumer, 
          reconciled against verified canonical datasets.
        </div>
      </div>

      {/* Metric Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Records Received"
          value={primaryPipeline.total_records_received.toLocaleString()}
          subValue={`Inserted: ${primaryPipeline.total_records_inserted.toLocaleString()}`}
          accentColor="cyan"
          icon={<Radio className="w-5 h-5 text-[#00f0ff]" />}
        />
        <MetricCard
          title="Deduplication Efficiency"
          value={`${primaryPipeline.global_duplicate_rate_pct.toFixed(2)}%`}
          subValue={`${primaryPipeline.total_duplicate_records_filtered.toLocaleString()} duplicates dropped`}
          accentColor="green"
          icon={<ShieldCheck className="w-5 h-5 text-[#00e676]" />}
        />
        <MetricCard
          title="Micro-Batches Processed"
          value={primaryPipeline.total_batches_processed}
          subValue={`Avg Duration: ${primaryPipeline.avg_batch_duration_ms.toFixed(1)} ms`}
          accentColor="gold"
          icon={<Cpu className="w-5 h-5 text-[#ffd700]" />}
        />
        <MetricCard
          title="Streaming Coverage"
          value={`${distribution.length > 0 ? (distribution.reduce((acc, d) => acc + d.ingestion_coverage_pct, 0) / distribution.length).toFixed(1) : '100'}%`}
          subValue="Cross-driver parity"
          accentColor="red"
          icon={<Activity className="w-5 h-5 text-[#ff1801]" />}
        />
      </div>

      {/* Kafka Broker & Spark Checkpoint Configuration */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="carbon-panel rounded-xl p-5 border border-[#263040]">
          <h3 className="text-sm font-bold uppercase tracking-wider text-white mb-4 flex items-center gap-2">
            <Radio className="w-4 h-4 text-[#ff1801]" />
            Kafka KRaft Broker Architecture
          </h3>
          <div className="space-y-3 text-xs font-mono">
            <div className="flex justify-between py-2 border-b border-[#263040]">
              <span className="text-slate-400">Bootstrap Server</span>
              <span className="text-white">{overview.kafka_broker.bootstrap_servers}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#263040]">
              <span className="text-slate-400">Cluster Mode</span>
              <span className="text-[#00e676]">{overview.kafka_broker.cluster_mode}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#263040]">
              <span className="text-slate-400">Topic</span>
              <span className="text-[#00f0ff]">{overview.kafka_broker.topic}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#263040]">
              <span className="text-slate-400">Partition Count</span>
              <span className="text-white">4 Partitions (Replication 1)</span>
            </div>
            <div className="flex justify-between py-2">
              <span className="text-slate-400">Producer Delivery</span>
              <span className="text-[#ffd700]">Idempotent Keyed (acks=all)</span>
            </div>
          </div>
        </div>

        <div className="carbon-panel rounded-xl p-5 border border-[#263040]">
          <h3 className="text-sm font-bold uppercase tracking-wider text-white mb-4 flex items-center gap-2">
            <HardDrive className="w-4 h-4 text-[#00f0ff]" />
            Spark Structured Streaming Recovery & Persistence
          </h3>
          <div className="space-y-3 text-xs font-mono">
            <div className="flex justify-between py-2 border-b border-[#263040]">
              <span className="text-slate-400">Trigger Mode</span>
              <span className="text-white">{overview.spark_structured_streaming.trigger_mode}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#263040]">
              <span className="text-slate-400">Watermark Delay</span>
              <span className="text-[#00f0ff]">{overview.spark_structured_streaming.watermark_delay}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#263040]">
              <span className="text-slate-400">Checkpoint Directory</span>
              <span className="text-slate-300 text-[11px] truncate max-w-[280px]">
                {overview.spark_structured_streaming.checkpoint_directory}
              </span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#263040]">
              <span className="text-slate-400">Fault Recovery</span>
              <span className="text-[#00e676]">{overview.spark_structured_streaming.idempotent_recovery}</span>
            </div>
            <div className="flex justify-between py-2">
              <span className="text-slate-400">Sink Target</span>
              <span className="text-white">PostgreSQL (streaming.telemetry_events)</span>
            </div>
          </div>
        </div>
      </div>

      {/* Driver Distribution Chart */}
      <div className="carbon-panel rounded-xl p-5 border border-[#263040]">
        <h3 className="text-sm font-bold uppercase tracking-wider text-white mb-4 flex items-center gap-2">
          <Activity className="w-4 h-4 text-[#00e676]" />
          Streaming Ingestion Volume & Parity by Driver
        </h3>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={distribution}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
              <XAxis dataKey="driver_id" stroke="#64748b" tick={{ fontSize: 11 }} />
              <YAxis stroke="#64748b" tick={{ fontSize: 11 }} />
              <Tooltip
                contentStyle={{ backgroundColor: '#12161f', borderColor: '#263040', fontSize: 12 }}
                formatter={(val: any) => [val.toLocaleString(), 'Records Ingested']}
              />
              <Bar dataKey="streaming_record_count" fill="#ff1801" radius={[4, 4, 0, 0]}>
                {distribution.map((_, index) => (
                  <Cell key={`cell-${index}`} fill={index % 2 === 0 ? '#ff1801' : '#00f0ff'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Micro-Batch Processing History Table */}
      <div className="carbon-panel rounded-xl p-5 border border-[#263040]">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-bold uppercase tracking-wider text-white flex items-center gap-2">
            <RefreshCw className="w-4 h-4 text-[#ffd700]" />
            Streaming Micro-Batch Ledger
          </h3>
          <span className="text-xs font-mono text-slate-400">
            {batchHistory.length} Recorded Execution Cycles
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-[#12161f] text-slate-400 uppercase text-[10px] tracking-wider border-b border-[#263040]">
              <tr>
                <th className="py-2.5 px-3">Batch ID</th>
                <th className="py-2.5 px-3">Query Name</th>
                <th className="py-2.5 px-3 text-right">Records Input</th>
                <th className="py-2.5 px-3 text-right">Records Inserted</th>
                <th className="py-2.5 px-3 text-right">Duplicates Filtered</th>
                <th className="py-2.5 px-3 text-right">Duration (ms)</th>
                <th className="py-2.5 px-3 text-center">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#263040]">
              {batchHistory.map((batch, idx) => (
                <tr key={idx} className="hover:bg-[#12161f]/60 transition-colors">
                  <td className="py-2 px-3 text-white font-bold">#{batch.batch_id ?? idx}</td>
                  <td className="py-2 px-3 text-slate-300">{batch.query_name ?? 'telemetry_sink'}</td>
                  <td className="py-2 px-3 text-right text-[#00f0ff]">
                    {(batch.num_input_rows ?? batch.records_received ?? 0).toLocaleString()}
                  </td>
                  <td className="py-2 px-3 text-right text-[#00e676]">
                    {(batch.num_output_rows ?? batch.records_inserted ?? 0).toLocaleString()}
                  </td>
                  <td className="py-2 px-3 text-right text-[#ffd700]">
                    {(batch.duplicates_filtered ?? (batch.num_input_rows - batch.num_output_rows) ?? 0).toLocaleString()}
                  </td>
                  <td className="py-2 px-3 text-right text-slate-300">
                    {batch.duration_ms ?? batch.batch_duration_ms ?? 0} ms
                  </td>
                  <td className="py-2 px-3 text-center">
                    <span className="px-2 py-0.5 rounded text-[10px] bg-[#00e676]/20 text-[#00e676] border border-[#00e676]/40">
                      SUCCESS
                    </span>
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
