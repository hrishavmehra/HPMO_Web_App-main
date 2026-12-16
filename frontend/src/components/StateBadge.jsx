import React from 'react';
import { stateLabel } from '../utils/formatters';

const STATE_STYLES = {
  completed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  out_of_memory: 'bg-rose-50 text-rose-700 border-rose-200',
  failed: 'bg-amber-50 text-amber-700 border-amber-200',
  timeout: 'bg-orange-50 text-orange-700 border-orange-200',
  cancelled: 'bg-slate-100 text-slate-600 border-slate-200',
};

export default function StateBadge({ state }) {
  const key = String(state || 'unknown').toLowerCase();
  const cls = STATE_STYLES[key] || 'bg-slate-100 text-slate-600 border-slate-200';
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border ${cls}`}
    >
      <span
        className={`w-1.5 h-1.5 rounded-full ${
          key === 'completed'
            ? 'bg-emerald-500'
            : key === 'out_of_memory'
            ? 'bg-rose-500'
            : key === 'failed'
            ? 'bg-amber-500'
            : key === 'timeout'
            ? 'bg-orange-500'
            : 'bg-slate-400'
        }`}
      />
      {stateLabel(key)}
    </span>
  );
}
