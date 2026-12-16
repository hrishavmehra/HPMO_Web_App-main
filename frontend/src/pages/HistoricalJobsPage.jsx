import React, { useCallback, useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Database, Filter, RotateCcw, Search, X } from 'lucide-react';

import { hpmoApi } from '../api/client';
import ErrorState from '../components/ErrorState';
import LoadingState from '../components/LoadingState';
import StateBadge from '../components/StateBadge';
import { formatDuration, formatGbFromMb, formatMb, formatPercent } from '../utils/formatters';

export default function HistoricalJobsPage() {
  const [filters, setFilters] = useState({
    search: '',
    state: '',
    partition: '',
    min_cpus: '',
    max_cpus: '',
    min_mem: '',
    max_mem: '',
  });
  const [appliedFilters, setAppliedFilters] = useState({});
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [selectedJob, setSelectedJob] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const fetchJobs = useCallback(async (queryFilters, targetPage) => {
    setLoading(true);
    setError(null);
    try {
      const res = await hpmoApi.getJobs({
        ...queryFilters,
        page: targetPage,
        page_size: pageSize,
      });
      setData(res);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchJobs(appliedFilters, page);
  }, [appliedFilters, page, fetchJobs]);

  const handleApplyFilters = (e) => {
    e.preventDefault();
    setPage(1);
    setAppliedFilters({ ...filters });
  };

  const handleResetFilters = () => {
    const cleared = {
      search: '',
      state: '',
      partition: '',
      min_cpus: '',
      max_cpus: '',
      min_mem: '',
      max_mem: '',
    };
    setFilters(cleared);
    setPage(1);
    setAppliedFilters({});
  };

  const handleOpenDetail = async (recordId) => {
    setDetailLoading(true);
    try {
      const detail = await hpmoApi.getJobDetail(recordId);
      setSelectedJob(detail);
    } catch (err) {
      setError(err);
    } finally {
      setDetailLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900 tracking-tight">
          Historical Jobs Explorer
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Browse, filter, and inspect historical HPC workload records stored in the ChromaDB knowledge base.
        </p>
      </div>

      {/* Filter Bar */}
      <form
        onSubmit={handleApplyFilters}
        className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4"
      >
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Record ID Search
            </label>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                placeholder="e.g. hpmo_kb_00042"
                value={filters.search}
                onChange={(e) => setFilters((p) => ({ ...p, search: e.target.value }))}
                className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Execution State
            </label>
            <select
              value={filters.state}
              onChange={(e) => setFilters((p) => ({ ...p, state: e.target.value }))}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">All States</option>
              {(data?.available_states || ['completed', 'out_of_memory', 'failed', 'cancelled', 'timeout']).map(
                (st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                )
              )}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Partition
            </label>
            <select
              value={filters.partition}
              onChange={(e) => setFilters((p) => ({ ...p, partition: e.target.value }))}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">All Partitions</option>
              {(data?.available_partitions || ['htc', 'hpc', 'gpu']).map((part) => (
                <option key={part} value={part}>
                  {part}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              CPU Range (Min – Max)
            </label>
            <div className="flex items-center gap-2">
              <input
                type="number"
                min={1}
                placeholder="Min"
                value={filters.min_cpus}
                onChange={(e) => setFilters((p) => ({ ...p, min_cpus: e.target.value }))}
                className="w-full px-2.5 py-2 rounded-lg border border-slate-300 text-sm tabular-nums"
              />
              <span className="text-slate-400">–</span>
              <input
                type="number"
                min={1}
                placeholder="Max"
                value={filters.max_cpus}
                onChange={(e) => setFilters((p) => ({ ...p, max_cpus: e.target.value }))}
                className="w-full px-2.5 py-2 rounded-lg border border-slate-300 text-sm tabular-nums"
              />
            </div>
          </div>
        </div>

        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 pt-1">
          <div className="w-full sm:w-80">
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Requested Memory Range (MB)
            </label>
            <div className="flex items-center gap-2">
              <input
                type="number"
                min={0}
                placeholder="Min MB"
                value={filters.min_mem}
                onChange={(e) => setFilters((p) => ({ ...p, min_mem: e.target.value }))}
                className="w-full px-2.5 py-2 rounded-lg border border-slate-300 text-sm tabular-nums"
              />
              <span className="text-slate-400">–</span>
              <input
                type="number"
                min={0}
                placeholder="Max MB"
                value={filters.max_mem}
                onChange={(e) => setFilters((p) => ({ ...p, max_mem: e.target.value }))}
                className="w-full px-2.5 py-2 rounded-lg border border-slate-300 text-sm tabular-nums"
              />
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={handleResetFilters}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <RotateCcw className="w-4 h-4" />
              Reset
            </button>
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-navy-900 text-white text-sm font-semibold hover:bg-navy-800"
            >
              <Filter className="w-4 h-4" />
              Apply Filters
            </button>
          </div>
        </div>
      </form>

      {/* Results Table */}
      {loading ? (
        <LoadingState label="Fetching historical jobs..." />
      ) : error ? (
        <ErrorState
          title="Unable to Load Historical Jobs"
          message={error.message}
          code={error.code}
          onRetry={() => fetchJobs(appliedFilters, page)}
        />
      ) : data && data.items.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-xl p-10 text-center">
          <Database className="w-8 h-8 text-slate-300 mx-auto" />
          <p className="mt-2 text-base font-semibold text-navy-900">
            No matching historical jobs found
          </p>
          <p className="mt-1 text-sm text-slate-500">
            Try relaxing your CPU, memory, partition, or execution state filters.
          </p>
        </div>
      ) : (
        data && (
          <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between text-xs text-slate-500">
              <span>
                Showing <strong className="text-navy-900">{data.items.length}</strong> of{' '}
                <strong className="text-navy-900">{data.total.toLocaleString()}</strong> matching records
              </span>
              <span>
                Page {data.page} of {data.total_pages}
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Record ID</th>
                    <th className="px-4 py-3 font-semibold">Partition</th>
                    <th className="px-4 py-3 font-semibold text-right">CPUs</th>
                    <th className="px-4 py-3 font-semibold text-right">GPUs</th>
                    <th className="px-4 py-3 font-semibold text-right">Requested Mem</th>
                    <th className="px-4 py-3 font-semibold text-right">Actual Peak Mem</th>
                    <th className="px-4 py-3 font-semibold text-right">Utilization</th>
                    <th className="px-4 py-3 font-semibold">State</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.items.map((job) => (
                    <tr
                      key={job.record_id}
                      onClick={() => handleOpenDetail(job.record_id)}
                      className="hover:bg-slate-50 cursor-pointer transition-colors"
                    >
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-blue-700">
                        {job.record_id}
                      </td>
                      <td className="px-4 py-3">
                        <span className="font-mono text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                          {job.features.partition}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums">{job.features.alloccpus}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{job.features.allocgpus}</td>
                      <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                        {formatMb(job.features.allocmem)}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums font-semibold text-navy-900">
                        {job.maxrss !== null ? formatMb(job.maxrss) : 'Missing'}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-slate-600">
                        {job.utilization_percent !== null
                          ? formatPercent(job.utilization_percent)
                          : '—'}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <StateBadge state={job.state} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            <div className="px-5 py-3.5 border-t border-slate-200 bg-slate-50 flex items-center justify-between">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <ChevronLeft className="w-4 h-4" />
                Previous
              </button>
              <span className="text-xs text-slate-600">
                Page <strong>{data.page}</strong> / {data.total_pages}
              </span>
              <button
                type="button"
                disabled={page >= data.total_pages}
                onClick={() => setPage((p) => Math.min(data.total_pages, p + 1))}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                Next
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        )
      )}

      {/* Job Detail Modal */}
      {(selectedJob || detailLoading) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-navy-950/50">
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl max-w-lg w-full overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="text-base font-bold text-navy-900">
                  Historical Job Details
                </h3>
                {selectedJob && (
                  <p className="text-xs font-mono text-slate-500">{selectedJob.record_id}</p>
                )}
              </div>
              <button
                type="button"
                onClick={() => setSelectedJob(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {detailLoading && !selectedJob ? (
              <div className="p-8 text-center text-sm text-slate-500">Loading details...</div>
            ) : (
              selectedJob && (
                <div className="p-5 space-y-4 text-sm">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">Execution State</span>
                    <StateBadge state={selectedJob.state} />
                  </div>

                  <div className="grid grid-cols-2 gap-3 bg-slate-50 p-4 rounded-lg border border-slate-200">
                    <div>
                      <p className="text-xs text-slate-500">Partition</p>
                      <p className="font-mono font-semibold text-navy-900">
                        {selectedJob.features.partition}
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-500">CPUs / GPUs</p>
                      <p className="font-semibold text-navy-900">
                        {selectedJob.features.alloccpus} CPUs · {selectedJob.features.allocgpus} GPUs
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-500">Time Limit</p>
                      <p className="font-semibold text-navy-900">
                        {selectedJob.features.timelimit.toLocaleString()}s ({formatDuration(selectedJob.features.timelimit)})
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-500">Steps</p>
                      <p className="font-semibold text-navy-900">{selectedJob.features.nsteps}</p>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div className="p-3.5 rounded-lg border border-slate-200">
                      <p className="text-xs text-slate-500">Requested Memory</p>
                      <p className="mt-1 font-bold text-navy-900 tabular-nums">
                        {formatMb(selectedJob.features.allocmem)}
                      </p>
                      <p className="text-xs text-slate-400">
                        {formatGbFromMb(selectedJob.features.allocmem)}
                      </p>
                    </div>
                    <div className="p-3.5 rounded-lg border border-slate-200">
                      <p className="text-xs text-slate-500">Actual Peak (MaxRSS)</p>
                      <p className="mt-1 font-bold text-blue-700 tabular-nums">
                        {selectedJob.maxrss !== null ? formatMb(selectedJob.maxrss) : 'Missing'}
                      </p>
                      <p className="text-xs text-slate-400">
                        {selectedJob.maxrss !== null ? formatGbFromMb(selectedJob.maxrss) : '—'}
                      </p>
                    </div>
                    <div className="p-3.5 rounded-lg border border-slate-200">
                      <p className="text-xs text-slate-500">Memory Utilization</p>
                      <p className="mt-1 font-bold text-navy-900 tabular-nums">
                        {selectedJob.utilization_percent !== null
                          ? formatPercent(selectedJob.utilization_percent)
                          : 'N/A'}
                      </p>
                    </div>
                    <div className="p-3.5 rounded-lg border border-slate-200">
                      <p className="text-xs text-slate-500">Memory Wastage</p>
                      <p className="mt-1 font-bold text-amber-700 tabular-nums">
                        {selectedJob.wastage_mb !== null ? formatMb(selectedJob.wastage_mb) : 'N/A'}
                      </p>
                    </div>
                  </div>
                </div>
              )
            )}
          </div>
        </div>
      )}
    </div>
  );
}
