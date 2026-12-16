import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertOctagon,
  ArrowRight,
  CheckCircle2,
  Database,
  Gauge,
  HardDrive,
  RefreshCw,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { hpmoApi } from '../api/client';
import ConfidenceBadge from '../components/ConfidenceBadge';
import ErrorState from '../components/ErrorState';
import LoadingState from '../components/LoadingState';
import MetricCard from '../components/MetricCard';
import { formatGbFromMb, formatMb, formatPercent, formatTimestamp, stateLabel } from '../utils/formatters';

const STATE_COLORS = {
  completed: '#10b981',
  out_of_memory: '#ef4444',
  failed: '#f59e0b',
  timeout: '#f97316',
  cancelled: '#64748b',
};

export default function DashboardPage({ onNavigate, onSelectRecommendation }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadDashboard = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await hpmoApi.getDashboard();
      setData(res);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard();
  }, []);

  if (loading) {
    return <LoadingState label="Querying ChromaDB knowledge base & workload metrics..." />;
  }

  if (error) {
    return (
      <ErrorState
        title="Knowledge Base Connection Error"
        message={error.message}
        code={error.code}
        onRetry={loadDashboard}
      />
    );
  }

  if (!data) return null;

  const stateChartData = data.state_distribution.map((item) => ({
    ...item,
    label: stateLabel(item.state),
    color: STATE_COLORS[item.state] || '#3b82f6',
  }));

  const reqVsActualChart = data.requested_vs_actual.slice(0, 20).map((item) => ({
    id: item.record_id.replace('hpmo_kb_', '#'),
    requested: Math.round(item.requested_mb),
    actual: Math.round(item.actual_peak_mb),
  }));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight">
            HPC Workload Overview
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Live telemetry from <span className="font-mono text-slate-700">{data.data_source}</span>
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={loadDashboard}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-slate-200 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50 transition-colors"
          >
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => onNavigate('recommend')}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-900 text-white text-sm font-semibold hover:bg-navy-800 transition-colors shadow-sm"
          >
            New Recommendation
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <MetricCard
          title="Knowledge Base Jobs"
          value={data.total_historical_jobs.toLocaleString()}
          subtitle={`Indexed in ChromaDB`}
          icon={Database}
          accent="blue"
        />
        <MetricCard
          title="Completed Jobs"
          value={data.completed_jobs.toLocaleString()}
          subtitle={`${formatPercent((data.completed_jobs / Math.max(data.total_historical_jobs, 1)) * 100)} completion rate`}
          icon={CheckCircle2}
          accent="emerald"
        />
        <MetricCard
          title="OOM Failures"
          value={data.oom_jobs.toLocaleString()}
          subtitle={`${formatPercent((data.oom_jobs / Math.max(data.total_historical_jobs, 1)) * 100, 2)} of indexed jobs`}
          icon={AlertOctagon}
          accent="rose"
        />
        <MetricCard
          title="Avg Memory Utilization"
          value={formatPercent(data.avg_memory_utilization_percent)}
          subtitle={`Peak ${formatMb(data.avg_peak_memory_mb)} avg`}
          icon={Gauge}
          accent="blue"
        />
        <MetricCard
          title="Total Memory Wastage"
          value={`${data.total_memory_wastage_gb.toLocaleString()} GB`}
          subtitle={`Avg req ${formatMb(data.avg_requested_memory_mb)}`}
          icon={HardDrive}
          accent="amber"
        />
      </div>

      {/* Charts Row 1 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Memory Utilization Distribution */}
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="mb-4">
            <h2 className="text-base font-semibold text-navy-900">
              Memory Utilization Distribution
            </h2>
            <p className="text-xs text-slate-500">
              Actual Peak RSS as a percentage of user-requested memory
            </p>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.utilization_distribution} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="bucket" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis tick={{ fontSize: 12, fill: '#475569' }} />
                <Tooltip
                  formatter={(value, _name, props) => [
                    `${value} jobs (${props.payload.percentage}%)`,
                    'Count',
                  ]}
                  contentStyle={{ borderRadius: '8px', borderColor: '#e2e8f0', fontSize: '12px' }}
                />
                <Bar dataKey="count" fill="#2563eb" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Job Execution State Distribution */}
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="mb-4">
            <h2 className="text-base font-semibold text-navy-900">
              Job Execution State Distribution
            </h2>
            <p className="text-xs text-slate-500">
              Historical job outcomes across the knowledge base
            </p>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={stateChartData}
                  dataKey="count"
                  nameKey="label"
                  cx="50%"
                  cy="46%"
                  innerRadius={58}
                  outerRadius={92}
                  paddingAngle={2}
                >
                  {stateChartData.map((entry) => (
                    <Cell key={entry.state} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip
                  formatter={(value, name, props) => [
                    `${value} jobs (${props.payload.percentage}%)`,
                    name,
                  ]}
                  contentStyle={{ borderRadius: '8px', borderColor: '#e2e8f0', fontSize: '12px' }}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Charts Row 2 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Requested vs Actual Memory Comparison */}
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="mb-4">
            <h2 className="text-base font-semibold text-navy-900">
              Requested vs Actual Peak Memory (Sampled Jobs)
            </h2>
            <p className="text-xs text-slate-500">
              Visualizing over-allocation gaps across sampled historical jobs (MB)
            </p>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={reqVsActualChart} margin={{ top: 8, right: 12, left: 4, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="id" tick={{ fontSize: 10, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip
                  formatter={(val) => `${Number(val).toLocaleString()} MB`}
                  contentStyle={{ borderRadius: '8px', borderColor: '#e2e8f0', fontSize: '12px' }}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="requested" name="Requested (MB)" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="actual" name="Actual Peak (MB)" fill="#1d4ed8" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Historical Memory Usage by Partition */}
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="mb-4">
            <h2 className="text-base font-semibold text-navy-900">
              Historical Memory Trends by Partition
            </h2>
            <p className="text-xs text-slate-500">
              Average requested memory, actual peak RSS, and wastage per partition (MB)
            </p>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.partition_trends} margin={{ top: 8, right: 12, left: 4, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip
                  formatter={(val) => `${Number(val).toLocaleString()} MB`}
                  contentStyle={{ borderRadius: '8px', borderColor: '#e2e8f0', fontSize: '12px' }}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="avg_requested_mb" name="Avg Requested (MB)" fill="#0f1f3d" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_actual_mb" name="Avg Peak RSS (MB)" fill="#2563eb" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_wastage_mb" name="Avg Wastage (MB)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Recent Memory Recommendations */}
      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-navy-900">
              Recent Memory Recommendations
            </h2>
            <p className="text-xs text-slate-500">
              Persisted RAG + LLM optimization sessions
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('recommend')}
            className="text-xs font-semibold text-blue-600 hover:text-blue-700"
          >
            + Generate New
          </button>
        </div>

        {data.recent_recommendations.length === 0 ? (
          <div className="p-8 text-center">
            <Activity className="w-8 h-8 text-slate-300 mx-auto" />
            <p className="mt-2 text-sm font-medium text-slate-700">
              No recommendations generated yet
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Submit an incoming HPC job configuration to generate your first evidence-backed recommendation.
            </p>
            <button
              type="button"
              onClick={() => onNavigate('recommend')}
              className="mt-4 inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700 transition-colors"
            >
              Launch Memory Recommender
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-5 py-3 font-semibold">Timestamp</th>
                  <th className="px-5 py-3 font-semibold">Partition / CPUs</th>
                  <th className="px-5 py-3 font-semibold text-right">Requested</th>
                  <th className="px-5 py-3 font-semibold text-right">Est. Peak</th>
                  <th className="px-5 py-3 font-semibold text-right">Recommended</th>
                  <th className="px-5 py-3 font-semibold text-right">Delta</th>
                  <th className="px-5 py-3 font-semibold">Confidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.recent_recommendations.map((rec) => (
                  <tr
                    key={rec.recommendation_id}
                    onClick={() => onSelectRecommendation(rec.recommendation_id)}
                    className="hover:bg-slate-50 cursor-pointer transition-colors"
                  >
                    <td className="px-5 py-3 text-slate-600 whitespace-nowrap">
                      {formatTimestamp(rec.created_at)}
                    </td>
                    <td className="px-5 py-3">
                      <span className="font-mono text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                        {rec.partition}
                      </span>
                      <span className="ml-2 text-xs text-slate-500">
                        {rec.alloccpus} CPU · {rec.allocgpus} GPU
                      </span>
                    </td>
                    <td className="px-5 py-3 text-right tabular-nums text-slate-600">
                      {formatMb(rec.original_requested_memory_mb)}
                    </td>
                    <td className="px-5 py-3 text-right tabular-nums text-slate-600">
                      {formatMb(rec.estimated_peak_memory_mb)}
                    </td>
                    <td className="px-5 py-3 text-right tabular-nums font-semibold text-navy-900">
                      {formatMb(rec.recommended_memory_mb)} ({formatGbFromMb(rec.recommended_memory_mb)})
                    </td>
                    <td className="px-5 py-3 text-right tabular-nums">
                      <span
                        className={`font-medium ${
                          rec.memory_savings_mb >= 0 ? 'text-emerald-600' : 'text-amber-600'
                        }`}
                      >
                        {rec.memory_savings_mb >= 0 ? '-' : '+'}
                        {formatMb(Math.abs(rec.memory_savings_mb))} ({Math.abs(rec.memory_savings_percent).toFixed(1)}%)
                      </span>
                    </td>
                    <td className="px-5 py-3">
                      <ConfidenceBadge confidence={rec.confidence} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
