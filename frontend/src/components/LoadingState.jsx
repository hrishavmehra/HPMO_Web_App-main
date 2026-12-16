import React from 'react';
import { Loader2 } from 'lucide-react';

export default function LoadingState({ label = 'Loading HPC workload data...' }) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-12 flex flex-col items-center justify-center text-slate-500 shadow-sm">
      <Loader2 className="w-7 h-7 animate-spin text-blue-600" />
      <p className="mt-3 text-sm font-medium">{label}</p>
    </div>
  );
}
