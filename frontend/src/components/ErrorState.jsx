import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

export default function ErrorState({
  title = 'Data Unavailable',
  message = 'Unable to load data from the HPMO backend.',
  code,
  onRetry,
}) {
  return (
    <div className="bg-white border border-rose-200 rounded-xl p-8 text-center max-w-2xl mx-auto my-8 shadow-sm">
      <div className="mx-auto w-12 h-12 rounded-full bg-rose-50 border border-rose-100 flex items-center justify-center text-rose-600">
        <AlertTriangle className="w-6 h-6" />
      </div>
      <h3 className="mt-4 text-lg font-semibold text-navy-900">{title}</h3>
      <p className="mt-2 text-sm text-slate-600 leading-relaxed">{message}</p>
      {(code === 'network_error' || code === 'client_timeout') && (
        <p className="mt-2 text-xs text-slate-500">
          Note: Free-tier cloud backends spin down after inactivity and may take up to 60 seconds to wake up.
        </p>
      )}
      {code && (
        <p className="mt-2 text-xs font-mono text-slate-400">Error code: {code}</p>
      )}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-5 inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-900 text-white text-sm font-medium hover:bg-navy-800 transition-colors"
        >
          <RefreshCw className="w-4 h-4" />
          Retry Connection
        </button>
      )}
    </div>
  );
}
