import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  FlaskConical,
  Gauge,
  HardDrive,
  RefreshCw,
  TrendingDown,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts';

import { hpmoApi } from '../api/client';
import ErrorState from '../components/ErrorState';
import LoadingState from '../components/LoadingState';
import MetricCard from '../components/MetricCard';
import { formatMb, formatPercent } from '../utils/formatters';

export default function AnalyticsPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadAnalytics = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await hpmoApi.getAnalytics();
      setData(res);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAnalytics();
  }, []);

  if (loading) {
    return <LoadingState label="Computing workload utilization, wastage & OOM analytics..." />;
  }

  if (error) {
    return (
      <ErrorState
        title="Analytics Unavailable"
        message={error.message}
        code={error.code}
        onRetry={loadAnalytics}
      />
    );
  }

  if (!data) return null;

  const completedScatter = data.requested_vs_actual_scatter.filter(
    (p) => p.state === 'completed'
  );
  const nonCompletedScatter = data.requested_vs_actual_scatter.filter(
    (p) => p.state !== 'completed'
  );

  const heldoutChart = data.heldout_evaluation.available
    ? [
        {
          method: 'Global Median Baseline',
          mae: data.heldout_evaluation.baseline_mae_gb,
          rmse: data.heldout_evaluation.baseline_rmse_gb,
        },
        {
          method: 'Structured Retrieval',
          mae: data.heldout_evaluation.structured_mae_gb,
          rmse: data.heldout_evaluation.structured_rmse_gb,
        },
        {
          method: 'Semantic Retrieval',
          mae: data.heldout_evaluation.semantic_mae_gb,
          rmse: data.heldout_evaluation.semantic_rmse_gb,
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight">
            Workload Memory Analytics
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Scope: <span className="font-medium text-slate-700">{data.knowledge_base_scope}</span>
          </p>
        </div>
        <button
          type="button"
          onClick={loadAnalytics}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-slate-200 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50 self-start"
        >
          <RefreshCw className="w-4 h-4" />
          Refresh Analytics
        </button>
      </div>

      {/* KPI Summary */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <MetricCard
          title="Median Utilization"
          value={formatPercent(data.median_utilization_percent)}
          subtitle={`Mean: ${formatPercent(data.avg_utilization_percent)}`}
          icon={Gauge}
          accent="blue"
        />
        <MetricCard
          title="Total Memory Wastage"
          value={`${data.total_wastage_gb.toLocaleString()} GB`}
          subtitle={`Avg ${formatMb(data.avg_wastage_per_job_mb)} / job`}
          icon={HardDrive}
          accent="amber"
        />
        <MetricCard
          title="OOM Frequency"
          value={formatPercent(data.oom_rate_percent, 2)}
          subtitle={`${data.oom_jobs.toLocaleString()} OOM jobs`}
          icon={AlertTriangle}
          accent="rose"
        />
        <MetricCard
          title="Under-Allocated Jobs"
          value={formatPercent(data.under_allocated_rate_percent, 2)}
          subtitle={`${data.under_allocated_jobs.toLocaleString()} jobs exceeded allocmem or OOM`}
          icon={TrendingDown}
          accent="slate"
        />
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Utilization Histogram */}
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <h2 className="text-base font-semibold text-navy-900">
            Memory Utilization Distribution
          </h2>
          <p className="text-xs text-slate-500 mb-4">
            Share of jobs by peak-to-requested memory ratio
          </p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.utilization_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="bucket" tick={{ fontSize: 11, fill: '#475569' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip
                  formatter={(val, _n, props) => [`${val.toLocaleString()} jobs (${props.payload.percentage}%)`, 'Jobs']}
                  contentStyle={{ borderRadius: '8px', borderColor: '#e2e8f0', fontSize: '12px' }}
                />
                <Bar dataKey="count" fill="#2563eb" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Requested vs Actual Peak Scatter */}
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <h2 className="text-base font-semibold text-navy-900">
            Requested Memory vs Actual Peak RSS
          </h2>
          <p className="text-xs text-slate-500 mb-4">
            Sampled jobs showing over-allocation (below diagonal) vs OOM/under-allocation risk
          </p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart margin={{ top: 8, right: 16, bottom: 8, left: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  type="number"
                  dataKey="requested_mb"
                  name="Requested"
                  unit=" MB"
                  tick={{ fontSize: 11, fill: '#64748b' }}
                />
                <YAxis
                  type="number"
                  dataKey="actual_peak_mb"
                  name="Actual Peak"
                  unit=" MB"
                  tick={{ fontSize: 11, fill: '#64748b' }}
                />
                <ZAxis range={[45, 45]} />
                <Tooltip
                  cursor={{ strokeDasharray: '3 3' }}
                  formatter={(value) => `${Number(value).toLocaleString()} MB`}
                  contentStyle={{ borderRadius: '8px', borderColor: '#e2e8f0', fontSize: '12px' }}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Scatter name="Completed" data={completedScatter} fill="#2563eb" />
                <Scatter name="OOM / Non-Completed" data={nonCompletedScatter} fill="#ef4444" />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* CPU Tier & Partition Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <h2 className="text-base font-semibold text-navy-900">
            Memory Wastage by CPU Scale Tier
          </h2>
          <p className="text-xs text-slate-500 mb-4">
            Average requested vs peak RSS vs wastage across CPU concurrency tiers (MB)
          </p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.cpu_tier_comparison}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip
                  formatter={(val) => `${Number(val).toLocaleString()} MB`}
                  contentStyle={{ borderRadius: '8px', borderColor: '#e2e8f0', fontSize: '12px' }}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="avg_requested_mb" name="Avg Requested (MB)" fill="#0f1f3d" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_actual_mb" name="Avg Peak (MB)" fill="#2563eb" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_wastage_mb" name="Avg Wastage (MB)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Partition Table */}
        <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200">
            <h2 className="text-base font-semibold text-navy-900">
              Partition Efficiency Breakdown
            </h2>
            <p className="text-xs text-slate-500">
              Job volume, utilization, wastage, and OOM incidents per partition
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3 font-semibold">Partition</th>
                  <th className="px-4 py-3 font-semibold text-right">Jobs</th>
                  <th className="px-4 py-3 font-semibold text-right">Avg Util</th>
                  <th className="px-4 py-3 font-semibold text-right">Avg Wastage</th>
                  <th className="px-4 py-3 font-semibold text-right">OOMs</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.partition_breakdown.map((row) => (
                  <tr key={row.label} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-navy-900">
                      {row.label}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">{row.job_count.toLocaleString()}</td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      {formatPercent(row.avg_utilization_percent)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">{formatMb(row.avg_wastage_mb)}</td>
                    <td className="px-4 py-3 text-right tabular-nums font-semibold text-rose-600">
                      {row.oom_count.toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Baseline vs HPMO Comparison Section */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Live HPMO Comparison */}
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="flex items-center gap-2 mb-1">
            <BarChart3 className="w-5 h-5 text-blue-600" />
            <h2 className="text-base font-semibold text-navy-900">
              Live Baseline vs HPMO Recommendations
            </h2>
          </div>
          <p className="text-xs text-slate-500 mb-4">{data.live_hpmo_comparison.note}</p>

          {!data.live_hpmo_comparison.available ? (
            <div className="p-6 rounded-lg bg-slate-50 border border-slate-200 text-center text-sm text-slate-600">
              No live recommendation comparisons recorded yet. Generate a recommendation on the
              <span className="font-semibold text-navy-900"> New Memory Recommendation </span>
              page to track real baseline vs HPMO memory savings.
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-3">
              <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
                <p className="text-xs text-slate-500">Avg Baseline Requested</p>
                <p className="mt-1 text-lg font-bold text-navy-900 tabular-nums">
                  {formatMb(data.live_hpmo_comparison.avg_baseline_requested_mb)}
                </p>
              </div>
              <div className="p-4 rounded-lg bg-blue-50 border border-blue-200">
                <p className="text-xs text-blue-700">Avg HPMO Recommended</p>
                <p className="mt-1 text-lg font-bold text-blue-900 tabular-nums">
                  {formatMb(data.live_hpmo_comparison.avg_hpmo_recommended_mb)}
                </p>
              </div>
              <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
                <p className="text-xs text-slate-500">Avg Estimated Peak</p>
                <p className="mt-1 text-lg font-bold text-navy-900 tabular-nums">
                  {formatMb(data.live_hpmo_comparison.avg_estimated_peak_mb)}
                </p>
              </div>
              <div className="p-4 rounded-lg bg-emerald-50 border border-emerald-200">
                <p className="text-xs text-emerald-700">Avg Savings vs Baseline</p>
                <p className="mt-1 text-lg font-bold text-emerald-800 tabular-nums">
                  {formatPercent(data.live_hpmo_comparison.avg_savings_percent)}
                </p>
              </div>
            </div>
          )}
        </div>

        {/* Held-out Research Pilot Evaluation */}
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="flex items-center justify-between gap-2 mb-1">
            <div className="flex items-center gap-2">
              <FlaskConical className="w-5 h-5 text-blue-600" />
              <h2 className="text-base font-semibold text-navy-900">
                Research Held-Out Validation Results
              </h2>
            </div>
            {data.heldout_evaluation.source_file && (
              <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                {data.heldout_evaluation.source_file}
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500 mb-4">{data.heldout_evaluation.note}</p>

          {!data.heldout_evaluation.available ? (
            <div className="p-6 rounded-lg bg-slate-50 border border-slate-200 text-center text-sm text-slate-600">
              Held-out evaluation artifact not found in the configured path.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={heldoutChart}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="method" tick={{ fontSize: 11, fill: '#475569' }} />
                  <YAxis tick={{ fontSize: 11, fill: '#64748b' }} unit=" GB" />
                  <Tooltip
                    formatter={(val) => `${Number(val).toFixed(2)} GB`}
                    contentStyle={{ borderRadius: '8px', borderColor: '#e2e8f0', fontSize: '12px' }}
                  />
                  <Legend wrapperStyle={{ fontSize: '12px' }} />
                  <Bar dataKey="mae" name="MAE (GB)" fill="#2563eb" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="rmse" name="RMSE (GB)" fill="#0f1f3d" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
