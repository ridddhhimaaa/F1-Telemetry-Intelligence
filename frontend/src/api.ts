import {
  HealthStatus,
  RaceSummary,
  FastestLap,
  SectorBenchmark,
  LapDistribution,
  DriverListItem,
  DriverPerformanceSummary,
  TeammateComparison,
  HeadToHeadData,
  TelemetrySlice,
  CornerPerformance,
  SpeedTrap,
  BrakingZone,
  ViewMeta,
  ViewDataResponse,
  BenchmarkItem,
  SparkSummary,
  StreamingOverview,
  StreamingDriverDistribution,
  MLReadiness,
  MLModelStatus,
  MLAnomalyResponse,
  MLClusterResponse,
  MLPredictionResponse,
} from './types';

const BASE_URL = '/api';

async function fetchJson<T>(url: string): Promise<T> {
  const response = await fetch(`${BASE_URL}${url}`);
  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(`API Error ${response.status}: ${errorText || response.statusText}`);
  }
  return response.json();
}

export const api = {
  getHealth: () => fetchJson<HealthStatus>('/health'),
  getRaceSummary: () => fetchJson<RaceSummary>('/race/summary'),
  getFastestLaps: (limit = 20) => fetchJson<FastestLap[]>(`/race/fastest-laps?limit=${limit}`),
  getSectorBenchmarks: () => fetchJson<SectorBenchmark[]>('/race/sector-benchmarks'),
  getLapDistribution: () => fetchJson<LapDistribution[]>('/race/lap-distribution'),
  
  getDriversList: () => fetchJson<DriverListItem[]>('/drivers/list'),
  getDriverPerformance: (cleanOnly = true) => fetchJson<DriverPerformanceSummary[]>(`/drivers/summary?clean_only=${cleanOnly}`),
  getTeammateComparisons: () => fetchJson<TeammateComparison[]>('/drivers/teammates'),
  getHeadToHead: (driverA: string, driverB: string) => 
    fetchJson<HeadToHeadData>(`/drivers/head-to-head?driver_a=${driverA}&driver_b=${driverB}`),

  getTelemetrySlice: (driverId: string, lapNumber: number, step = 2, minD?: number, maxD?: number) => {
    let url = `/telemetry/slices?driver_id=${driverId}&lap_number=${lapNumber}&downsample_step=${step}`;
    if (minD !== undefined) url += `&min_distance=${minD}`;
    if (maxD !== undefined) url += `&max_distance=${maxD}`;
    return fetchJson<TelemetrySlice>(url);
  },
  getCorners: () => fetchJson<CornerPerformance[]>('/telemetry/corners'),
  getSpeedTraps: () => fetchJson<SpeedTrap[]>('/telemetry/speed-traps'),
  getBrakingZones: () => fetchJson<BrakingZone[]>('/telemetry/braking-zones'),
  getAvailableLaps: (driverId?: string) => 
    fetchJson<Array<{ driver_id: string; lap_number: number; lap_classification: string; lap_time_s: number | null }>>(
      driverId ? `/telemetry/available-laps?driver_id=${driverId}` : '/telemetry/available-laps'
    ),

  getAnalyticsViews: () => fetchJson<ViewMeta[]>('/analytics/views'),
  getViewData: (viewName: string, limit = 50, offset = 0, sortBy?: string, sortDir = 'asc') => {
    let url = `/analytics/view-data/${viewName}?limit=${limit}&offset=${offset}&sort_dir=${sortDir}`;
    if (sortBy) url += `&sort_by=${sortBy}`;
    return fetchJson<ViewDataResponse>(url);
  },
  getBenchmarks: () => fetchJson<{ benchmarks: BenchmarkItem[] }>('/analytics/benchmarks'),

  getSparkSummary: () => fetchJson<SparkSummary>('/spark/summary'),
  getSparkReconciliation: () => fetchJson<any[]>('/spark/reconciliation-table'),

  getStreamingOverview: () => fetchJson<StreamingOverview>('/streaming/overview'),
  getStreamingDriverDistribution: () => fetchJson<StreamingDriverDistribution[]>('/streaming/driver-distribution'),
  getBatchHistory: (limit = 25) => fetchJson<any[]>(`/streaming/batch-history?limit=${limit}`),

  getMLReadiness: () => fetchJson<MLReadiness>('/ml/readiness'),
  getMLStatus: () => fetchJson<MLModelStatus>('/ml/status'),
  getMLAnomalies: (driver?: string, lap?: number, limit = 50) => {
    let url = `/ml/anomalies?limit=${limit}`;
    if (driver) url += `&driver=${driver}`;
    if (lap !== undefined) url += `&lap=${lap}`;
    return fetchJson<MLAnomalyResponse>(url);
  },
  getMLClusters: () => fetchJson<MLClusterResponse>('/ml/clusters'),
  getMLPredictions: () => fetchJson<MLPredictionResponse>('/ml/predictions'),
  getMLExperiments: () => fetchJson<any>('/ml/experiments'),
};
