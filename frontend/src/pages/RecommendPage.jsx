import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  Cpu,
  Info,
  Loader2,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';

import { hpmoApi } from '../api/client';
import { formatDuration, formatGbFromMb } from '../utils/formatters';

const DEFAULT_FORM = {
  alloccpus: 4,
  allocgpus: 0,
  allocmem: 32000,
  timelimit: 432000,
  partition: 'htc',
  nsteps: 1,
  top_k: 20,
};

const WORKLOAD_PRESETS = [
  {
    label: 'HTC Standard (4 CPU · 32 GB)',
    values: { alloccpus: 4, allocgpus: 0, allocmem: 32000, timelimit: 432000, partition: 'htc', nsteps: 1 },
  },
  {
    label: 'HPC Compute (20 CPU · 72 GB)',
    values: { alloccpus: 20, allocgpus: 0, allocmem: 72000, timelimit: 86400, partition: 'hpc', nsteps: 1 },
  },
  {
    label: 'HTC High-CPU (36 CPU · 53 GB)',
    values: { alloccpus: 36, allocgpus: 0, allocmem: 53250, timelimit: 604800, partition: 'htc', nsteps: 1 },
  },
  {
    label: 'GPU Workload (8 CPU · 1 GPU · 64 GB)',
    values: { alloccpus: 8, allocgpus: 1, allocmem: 64000, timelimit: 172800, partition: 'gpu', nsteps: 1 },
  },
];

export default function RecommendPage({ onRecommendationReady }) {
  const [form, setForm] = useState(DEFAULT_FORM);
  const [partitions, setPartitions] = useState(['htc', 'hpc', 'gpu']);
  const [partitionCounts, setPartitionCounts] = useState({});
  const [partitionsError, setPartitionsError] = useState(null);

  const [validationErrors, setValidationErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState(null);
  const [showAdvanced, setShowAdvanced] = useState(false);

  useEffect(() => {
    let cancelled = false;
    hpmoApi
      .getPartitions()
      .then((res) => {
        if (cancelled) return;
        if (res.partitions && res.partitions.length > 0) {
          setPartitions(res.partitions);
          setPartitionCounts(res.source_counts || {});
          setForm((prev) => ({
            ...prev,
            partition: res.partitions.includes(prev.partition)
              ? prev.partition
              : res.partitions[0],
          }));
        }
      })
      .catch((err) => {
        if (!cancelled) setPartitionsError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const validate = (values) => {
    const errs = {};
    const cpus = Number(values.alloccpus);
    const gpus = Number(values.allocgpus);
    const mem = Number(values.allocmem);
    const time = Number(values.timelimit);
    const steps = Number(values.nsteps);
    const topK = Number(values.top_k);

    if (!Number.isInteger(cpus) || cpus < 1 || cpus > 4096) {
      errs.alloccpus = 'Enter an integer between 1 and 4096 CPUs.';
    }
    if (!Number.isInteger(gpus) || gpus < 0 || gpus > 64) {
      errs.allocgpus = 'Enter an integer between 0 and 64 GPUs.';
    }
    if (!Number.isFinite(mem) || mem <= 0 || mem > 4194304) {
      errs.allocmem = 'Enter requested memory between 1 and 4,194,304 MB.';
    }
    if (!Number.isInteger(time) || time < 60 || time > 31536000) {
      errs.timelimit = 'Enter time limit between 60 and 31,536,000 seconds.';
    }
    if (!values.partition || !values.partition.trim()) {
      errs.partition = 'Please select a target cluster partition.';
    }
    if (!Number.isInteger(steps) || steps < 1 || steps > 10000) {
      errs.nsteps = 'Enter an integer between 1 and 10,000 steps.';
    }
    if (!Number.isInteger(topK) || topK < 1 || topK > 50) {
      errs.top_k = 'Top-K must be an integer between 1 and 50.';
    }
    return errs;
  };

  const handleFieldChange = (field, rawValue) => {
    setForm((prev) => ({ ...prev, [field]: rawValue }));
    if (validationErrors[field]) {
      setValidationErrors((prev) => {
        const next = { ...prev };
        delete next[field];
        return next;
      });
    }
    if (submitError) setSubmitError(null);
  };

  const handleReset = () => {
    setForm({
      ...DEFAULT_FORM,
      partition: partitions.includes('htc') ? 'htc' : partitions[0] || 'htc',
    });
    setValidationErrors({});
    setSubmitError(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const numericPayload = {
      alloccpus: Number(form.alloccpus),
      allocgpus: Number(form.allocgpus),
      allocmem: Number(form.allocmem),
      timelimit: Number(form.timelimit),
      partition: String(form.partition).trim().toLowerCase(),
      nsteps: Number(form.nsteps),
      top_k: Number(form.top_k),
    };

    const errs = validate(numericPayload);
    if (Object.keys(errs).length > 0) {
      setValidationErrors(errs);
      return;
    }

    setSubmitting(true);
    setSubmitError(null);
    try {
      const result = await hpmoApi.createRecommendation(numericPayload);
      onRecommendationReady(result);
    } catch (err) {
      setSubmitError(err);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900 tracking-tight">
          New Memory Recommendation
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Enter your Slurm job submission parameters. HPMO retrieves the most similar historical workloads from ChromaDB and reasons with an LLM to balance memory wastage against OOM risk.
        </p>
      </div>

      {/* Quick Presets */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2.5">
          Representative Workload Presets
        </p>
        <div className="flex flex-wrap gap-2">
          {WORKLOAD_PRESETS.map((preset) => (
            <button
              key={preset.label}
              type="button"
              onClick={() => {
                setForm((prev) => ({ ...prev, ...preset.values }));
                setValidationErrors({});
                setSubmitError(null);
              }}
              className="px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-medium text-slate-700 hover:bg-blue-50 hover:border-blue-200 hover:text-blue-700 transition-colors"
            >
              {preset.label}
            </button>
          ))}
        </div>
      </div>

      {partitionsError && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 flex items-start gap-3 text-sm text-amber-800">
          <Info className="w-4 h-4 mt-0.5 shrink-0" />
          <div>
            Could not refresh partitions from backend ({partitionsError}). Using default partition list.
          </div>
        </div>
      )}

      {submitError && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 flex items-start gap-3 text-sm text-rose-800">
          <AlertCircle className="w-5 h-5 mt-0.5 shrink-0 text-rose-600" />
          <div>
            <p className="font-semibold">Recommendation Generation Failed</p>
            <p className="mt-1">{submitError.message}</p>
            {submitError.code && (
              <p className="mt-1 text-xs font-mono text-rose-600">Code: {submitError.code}</p>
            )}
          </div>
        </div>
      )}

      {/* Job Configuration Form */}
      <form
        onSubmit={handleSubmit}
        noValidate
        className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden"
      >
        <div className="px-6 py-4 border-b border-slate-200 bg-slate-50/70 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Cpu className="w-5 h-5 text-blue-600" />
            <h2 className="text-base font-semibold text-navy-900">
              Submission-Time Job Requirements
            </h2>
          </div>
          <span className="text-xs text-slate-500">6 input features · No target leakage</span>
        </div>

        <div className="p-6 grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* 1. Allocated CPUs */}
          <div>
            <label htmlFor="alloccpus" className="block text-sm font-semibold text-navy-900">
              1. Allocated CPUs
            </label>
            <p className="text-xs text-slate-500 mt-0.5 mb-2">
              Total CPU cores requested (<code className="font-mono">alloccpus</code>)
            </p>
            <input
              id="alloccpus"
              type="number"
              min={1}
              max={4096}
              step={1}
              value={form.alloccpus}
              onChange={(e) => handleFieldChange('alloccpus', e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
            />
            {validationErrors.alloccpus && (
              <p className="mt-1.5 text-xs text-rose-600">{validationErrors.alloccpus}</p>
            )}
          </div>

          {/* 2. Allocated GPUs */}
          <div>
            <label htmlFor="allocgpus" className="block text-sm font-semibold text-navy-900">
              2. Allocated GPUs
            </label>
            <p className="text-xs text-slate-500 mt-0.5 mb-2">
              Number of GPU accelerators requested (<code className="font-mono">allocgpus</code>)
            </p>
            <input
              id="allocgpus"
              type="number"
              min={0}
              max={64}
              step={1}
              value={form.allocgpus}
              onChange={(e) => handleFieldChange('allocgpus', e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
            />
            {validationErrors.allocgpus && (
              <p className="mt-1.5 text-xs text-rose-600">{validationErrors.allocgpus}</p>
            )}
          </div>

          {/* 3. Requested Memory (MB) */}
          <div>
            <label htmlFor="allocmem" className="block text-sm font-semibold text-navy-900">
              3. Requested Memory (MB)
            </label>
            <p className="text-xs text-slate-500 mt-0.5 mb-2">
              User baseline memory request (<code className="font-mono">allocmem</code>) · ≈{' '}
              <span className="font-medium text-slate-700">{formatGbFromMb(form.allocmem)}</span>
            </p>
            <input
              id="allocmem"
              type="number"
              min={1}
              max={4194304}
              step={100}
              value={form.allocmem}
              onChange={(e) => handleFieldChange('allocmem', e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
            />
            {validationErrors.allocmem && (
              <p className="mt-1.5 text-xs text-rose-600">{validationErrors.allocmem}</p>
            )}
          </div>

          {/* 4. Time Limit (seconds) */}
          <div>
            <label htmlFor="timelimit" className="block text-sm font-semibold text-navy-900">
              4. Time Limit (seconds)
            </label>
            <p className="text-xs text-slate-500 mt-0.5 mb-2">
              Maximum wallclock duration (<code className="font-mono">timelimit</code>) · ≈{' '}
              <span className="font-medium text-slate-700">{formatDuration(form.timelimit)}</span>
            </p>
            <input
              id="timelimit"
              type="number"
              min={60}
              max={31536000}
              step={60}
              value={form.timelimit}
              onChange={(e) => handleFieldChange('timelimit', e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
            />
            {validationErrors.timelimit && (
              <p className="mt-1.5 text-xs text-rose-600">{validationErrors.timelimit}</p>
            )}
          </div>

          {/* 5. Partition */}
          <div>
            <label htmlFor="partition" className="block text-sm font-semibold text-navy-900">
              5. Partition
            </label>
            <p className="text-xs text-slate-500 mt-0.5 mb-2">
              Target Slurm queue populated from dataset (<code className="font-mono">partition</code>)
            </p>
            <select
              id="partition"
              value={form.partition}
              onChange={(e) => handleFieldChange('partition', e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
            >
              {partitions.map((part) => (
                <option key={part} value={part}>
                  {part}
                  {partitionCounts[part] ? ` (${partitionCounts[part].toLocaleString()} historical jobs)` : ''}
                </option>
              ))}
            </select>
            {validationErrors.partition && (
              <p className="mt-1.5 text-xs text-rose-600">{validationErrors.partition}</p>
            )}
          </div>

          {/* 6. Number of Steps */}
          <div>
            <label htmlFor="nsteps" className="block text-sm font-semibold text-navy-900">
              6. Number of Steps
            </label>
            <p className="text-xs text-slate-500 mt-0.5 mb-2">
              Slurm job step count (<code className="font-mono">nsteps</code>)
            </p>
            <input
              id="nsteps"
              type="number"
              min={1}
              max={10000}
              step={1}
              value={form.nsteps}
              onChange={(e) => handleFieldChange('nsteps', e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
            />
            {validationErrors.nsteps && (
              <p className="mt-1.5 text-xs text-rose-600">{validationErrors.nsteps}</p>
            )}
          </div>
        </div>

        {/* Advanced Retrieval Options */}
        <div className="px-6 pb-4">
          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-navy-900"
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />
            {showAdvanced ? 'Hide Retrieval Settings' : 'Configure Retrieval Settings (Top-K & Feature Weights)'}
          </button>

          {showAdvanced && (
            <div className="mt-3 p-4 rounded-lg bg-slate-50 border border-slate-200 grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label htmlFor="top_k" className="block text-xs font-semibold text-navy-900">
                  Top-K Retrieved Historical Records
                </label>
                <p className="text-xs text-slate-500 mt-0.5 mb-1.5">
                  Diversity-aware selection across unique job configurations (default 20)
                </p>
                <input
                  id="top_k"
                  type="number"
                  min={1}
                  max={50}
                  value={form.top_k}
                  onChange={(e) => handleFieldChange('top_k', e.target.value)}
                  className="w-32 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm tabular-nums"
                />
                {validationErrors.top_k && (
                  <p className="mt-1 text-xs text-rose-600">{validationErrors.top_k}</p>
                )}
              </div>
              <div className="text-xs text-slate-600 space-y-1">
                <p className="font-semibold text-navy-900">Active Similarity Feature Weights</p>
                <p>
                  Memory: <span className="font-mono">35%</span> · CPUs:{' '}
                  <span className="font-mono">30%</span> · Time Limit:{' '}
                  <span className="font-mono">15%</span> · Partition:{' '}
                  <span className="font-mono">10%</span> · GPUs:{' '}
                  <span className="font-mono">5%</span> · Steps:{' '}
                  <span className="font-mono">5%</span>
                </p>
              </div>
            </div>
          )}
        </div>

        {/* Form Actions */}
        <div className="px-6 py-4 bg-slate-50 border-t border-slate-200 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
          <button
            type="button"
            onClick={handleReset}
            disabled={submitting}
            className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50 transition-colors"
          >
            <RotateCcw className="w-4 h-4" />
            Reset
          </button>

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-lg bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 disabled:opacity-60 transition-colors shadow-sm"
          >
            {submitting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Retrieving Context & Reasoning with LLM...
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                Generate Memory Recommendation
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
}
