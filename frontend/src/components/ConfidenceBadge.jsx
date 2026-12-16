import React from 'react';

const CONFIDENCE_STYLES = {
  high: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  medium: 'bg-blue-50 text-blue-700 border-blue-200',
  low: 'bg-amber-50 text-amber-700 border-amber-200',
  insufficient: 'bg-rose-50 text-rose-700 border-rose-200',
};

export default function ConfidenceBadge({ confidence }) {
  const key = String(confidence || 'low').toLowerCase();
  const cls = CONFIDENCE_STYLES[key] || CONFIDENCE_STYLES.low;
  const label = key.charAt(0).toUpperCase() + key.slice(1);
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${cls}`}>
      {label} Confidence
    </span>
  );
}
