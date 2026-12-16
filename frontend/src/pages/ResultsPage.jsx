import React from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  Brain,
  CheckCircle2,
  Database,
  ShieldAlert,
  ShieldCheck,
  TrendingDown,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import ConfidenceBadge from '../components/ConfidenceBadge';
import MetricCard from '../components/MetricCard';
import StateBadge from '../components/StateBadge';
import { formatGbFromMb, formatMb, formatPercent } from '../utils/formatters';

function getSupportNote(job, supportingSet) {
  const isCited = supportingSet.has(job.record_id);
  if (job.state === 'out_of_memory') {
    return 'OOM Risk Signal — allocation insufficient';
  }
  if (job.state === 'completed') {
    if (isCited) return 'Primary Evidence — cited by LLM';
    return 'Completed baseline observation';
  }
  return `Non-completed (${job.state}) — cautionary only`;
}

export default function ResultsPage({ recommendation, onBackToRecommend }) {
  if (!recommendation) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-10 text-center max-w-xl mx-auto my-8">
        <p className="text-base font-semibold text-navy-900">
          No recommendation selected
        </p>
        <p className="mt-1 text-sm text-slate-500">
          Submit a job configuration to view RAG retrieval evidence and LLM memory recommendations.
        </p>
        <button
          type="button"
          onClick={onBackToRecommend}
          className="mt-4 inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700"
        >
          <ArrowLeft className="w-4 h-4" />
          Go to Job Configuration
        </button>
      </div>
    );
  }

  const r = recommendation;
  const supportingSet = new Set(r.supporting_records || []);
  const savingsPositive = r.memory_savings_mb >= 0;

  const comparisonChartData = [
    {
      name: 'Original Requested',
      memoryMb: Math.round(r.original_requested_memory_mb),
      color: '#94a3b8',
    },
    {
      name: 'Estimated Peak',
      memoryMb: Math.round(r.estimated_peak_memory_mb),
      color: '#0f1f3d',
    },
    {
      name: 'HPMO Recommended',
      memoryMb: Math.round(r.recommended_memory_mb),
      color: '#2563eb',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Top Action Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold text-navy-900 tracking-tight">
              Memory Recommendation Results
            </h1>
            <ConfidenceBadge confidence={r.confidence} />
            {r.recommendation_status === 'insufficient_evidence' && (
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200">
                Insufficient Historical Evidence
              </span>
            )}
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Session <span className="font-mono text-slate-700">{r.recommendation_id}</span> ·{' '}
            {r.job_config.alloccpus} CPUs · {r.job_config.allocgpus} GPUs · Partition{' '}
            <span className="font-mono text-slate-700">{r.job_config.partition}</span> · Model{' '}
            <span className="font-mono text-slate-700">{r.llm_model}</span>
          </p>
        </div>

        <button
          type="button"
          onClick={onBackToRecommend}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-900 text-white text-sm font-semibold hover:bg-navy-800 transition-colors shrink-0"
        >
          <ArrowLeft className="w-4 h-4" />
          Generate Another Recommendation
        </button>
      </div>

      {/* Warnings Banner */}
      {r.warnings && r.warnings.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 space-y-1.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-amber-900">
            <AlertTriangle className="w-4 h-4 text-amber-600" />
            Validation & Evidence Notices
          </div>
          <ul className="list-disc list-inside text-xs text-amber-800 space-y-1">
            {r.warnings.map((w, idx) => (
              <li key={idx}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Primary KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <MetricCard
          title="Recommended Memory"
          value={formatMb(r.recommended_memory_mb)}
          subtitle={formatGbFromMb(r.recommended_memory_mb)}
          icon={ShieldCheck}
          accent="blue"
        />
        <MetricCard
          title="Original Requested"
          value={formatMb(r.original_requested_memory_mb)}
          subtitle={formatGbFromMb(r.original_requested_memory_mb)}
          icon={Database}
          accent="slate"
        />
        <MetricCard
          title="Estimated Peak Memory"
          value={formatMb(r.estimated_peak_memory_mb)}
          subtitle={`Safety margin: +${formatPercent(r.safety_margin_percent)}`}
          icon={CheckCircle2}
          accent="emerald"
        />
        <MetricCard
          title={savingsPositive ? 'Projected Memory Savings' : 'Safety Buffer Increase'}
          value={`${savingsPositive ? '-' : '+'}${formatMb(Math.abs(r.memory_savings_mb))}`}
          subtitle={`${Math.abs(r.memory_savings_percent).toFixed(1)}% vs original request`}
          icon={TrendingDown}
          accent={savingsPositive ? 'emerald' : 'amber'}
        />
      </div>

      {/* Visual Comparison + Reasoning & Risk */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <h2 className="text-base font-semibold text-navy-900">
            Memory Allocation Comparison
          </h2>
          <p className="text-xs text-slate-500 mb-4">
            Original request vs estimated peak RSS vs HPMO recommended allocation (MB)
          </p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={comparisonChartData} margin={{ top: 10, right: 16, left: 6, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip
                  formatter={(val) => [`${Number(val).toLocaleString()} MB (${formatGbFromMb(val)})`, 'Memory']}
                  contentStyle={{ borderRadius: '8px', borderColor: '#e2e8f0', fontSize: '12px' }}
                />
                <Bar dataKey="memoryMb" radius={[6, 6, 0, 0]} barSize={54}>
                  {comparisonChartData.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="lg:col-span-7 space-y-4">
          {/* LLM Reasoning */}
          <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
            <div className="flex items-center gap-2 mb-2.5">
              <Brain className="w-5 h-5 text-blue-600" />
              <h2 className="text-base font-semibold text-navy-900">
                LLM Evidence-Based Reasoning
              </h2>
            </div>
            <p className="text-sm text-slate-700 leading-relaxed whitespace-pre-line">
              {r.reasoning}
            </p>
            {r.supporting_records && r.supporting_records.length > 0 && (
              <div className="mt-4 pt-3 border-t border-slate-100">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
                  Cited Supporting Records
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {r.supporting_records.map((id) => (
                    <span
                      key={id}
                      className="px-2.5 py-1 rounded-md bg-blue-50 text-blue-700 border border-blue-200 font-mono text-xs font-medium"
                    >
                      {id}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Risk Assessment */}
          <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
            <div className="flex items-center gap-2 mb-2">
              <ShieldAlert className="w-5 h-5 text-amber-600" />
              <h2 className="text-base font-semibold text-navy-900">
                OOM Risk & Trade-Off Assessment
              </h2>
            </div>
            <p className="text-sm text-slate-700 leading-relaxed whitespace-pre-line">
              {r.risk_assessment}
            </p>
          </div>
        </div>
      </div>

      {/* Retrieved Historical Jobs Table */}
      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-navy-900">
              Retrieved Historical Evidence (Top-{r.retrieval_summary.top_k_returned})
            </h2>
            <p className="text-xs text-slate-500">
              Diversity-aware retrieval across {r.retrieval_summary.unique_configs_in_top_k} distinct job configurations ·{' '}
              {r.retrieval_summary.completed_valid_maxrss_count} completed with valid MaxRSS ·{' '}
              {r.retrieval_summary.oom_count} OOM risk signal(s)
            </p>
          </div>
          <div className="text-xs text-slate-500 font-mono">
            Avg Sim: {formatPercent(r.retrieval_summary.avg_similarity * 100)} · Max Sim:{' '}
            {formatPercent(r.retrieval_summary.max_similarity * 100)}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="px-4 py-3 font-semibold">Record ID</th>
                <th className="px-4 py-3 font-semibold text-right">Similarity</th>
                <th className="px-4 py-3 font-semibold">Config (CPUs / GPUs / Part)</th>
                <th className="px-4 py-3 font-semibold text-right">Requested Mem</th>
                <th className="px-4 py-3 font-semibold text-right">Actual Peak Mem</th>
                <th className="px-4 py-3 font-semibold">Job State</th>
                <th className="px-4 py-3 font-semibold">Evidence Role</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {r.retrieved_jobs.map((job) => {
                const isCited = supportingSet.has(job.record_id);
                return (
                  <tr
                    key={job.record_id}
                    className={isCited ? 'bg-blue-50/40' : 'hover:bg-slate-50'}
                  >
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-navy-900 whitespace-nowrap">
                      {job.record_id}
                      {job.config_group_size > 1 && (
                        <span
                          className="ml-2 px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 font-sans font-normal text-[11px]"
                          title={`${job.config_group_size} identical historical jobs in KB`}
                        >
                          ×{job.config_group_size}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums font-medium text-blue-700">
                      {formatPercent(job.similarity * 100)}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 whitespace-nowrap">
                      {job.features.alloccpus} CPU · {job.features.allocgpus} GPU ·{' '}
                      <span className="font-mono">{job.features.partition}</span>
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-slate-600">
                      {formatMb(job.features.allocmem)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums font-semibold text-navy-900">
                      {job.maxrss !== null && job.maxrss !== undefined ? formatMb(job.maxrss) : 'Missing'}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <StateBadge state={job.state} />
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {getSupportNote(job, supportingSet)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
