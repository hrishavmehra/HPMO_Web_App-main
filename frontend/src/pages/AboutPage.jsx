import React from 'react';
import { Brain, Cpu, Database, Layers, ShieldCheck, SlidersHorizontal } from 'lucide-react';

const STAGES = [
  {
    step: 'Stage 1',
    title: 'Historical Workload Knowledge Base',
    icon: Database,
    description:
      'Connects read-only via LangChain Chroma to the existing persisted vector collection (hpmo_jobs_pilot_1000) containing 1,000 processed HPC Slurm jobs alongside the 12,000-record dataset.',
  },
  {
    step: 'Stage 2',
    title: 'Leakage-Free Job Representation',
    icon: Layers,
    description:
      'Strictly isolates the 6 submission-time features (alloccpus, allocgpus, allocmem, timelimit, partition, nsteps) from post-execution outcomes (maxrss, state) to prevent target leakage.',
  },
  {
    step: 'Stage 3',
    title: 'Diversity-Aware Structured Similarity Retrieval',
    icon: SlidersHorizontal,
    description:
      'Computes weighted normalized feature similarity (35% memory, 30% CPUs, 15% time limit, 10% partition, 5% GPUs, 5% steps) locally over ChromaDB records without calling quota-limited embedding APIs, grouping identical configurations so diverse nearby workloads remain represented in Top-K.',
  },
  {
    step: 'Stage 4',
    title: 'Evidence Context Construction',
    icon: Cpu,
    description:
      'Assembles an informative prompt context strictly from Top-K retrieved jobs, highlighting completed peak memory distributions (P50/P75/P90/Max), OOM risk signals, and cluster occurrence statistics.',
  },
  {
    step: 'Stage 5',
    title: 'LLM Reasoning & Guardrailed Validation',
    icon: Brain,
    description:
      'Invokes the configured LLM provider to reason over retrieved historical evidence, enforce a justified safety margin, treat OOM records strictly as risk signals, validate output via Pydantic, and apply configurable memory bounds.',
  },
];

export default function AboutPage() {
  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div className="bg-navy-900 text-white rounded-xl p-6 sm:p-8 shadow-sm">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-600/20 border border-blue-400/30 text-blue-200 text-xs font-semibold">
          <ShieldCheck className="w-4 h-4" />
          Research-to-Production Architecture
        </div>
        <h1 className="mt-4 text-2xl sm:text-3xl font-bold tracking-tight">
          About HPMO (HPC Memory Optimization)
        </h1>
        <p className="mt-2 text-sm sm:text-base text-slate-300 leading-relaxed">
          High-Performance Computing users routinely over-request RAM to avoid Out-Of-Memory (OOM) kills, stranding cluster capacity. HPMO combines structured Retrieval-Augmented Generation (RAG) over historical Slurm traces with LLM reasoning to recommend right-sized memory allocations that minimize wastage while safeguarding job reliability.
        </p>
      </div>

      <div className="space-y-4">
        <h2 className="text-lg font-bold text-navy-900">5-Stage RAG Recommendation Pipeline</h2>
        <div className="grid grid-cols-1 gap-4">
          {STAGES.map((stage) => {
            const Icon = stage.icon;
            return (
              <div
                key={stage.step}
                className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm flex items-start gap-4"
              >
                <div className="w-10 h-10 rounded-lg bg-blue-50 border border-blue-100 text-blue-600 flex items-center justify-center shrink-0">
                  <Icon className="w-5 h-5" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono font-semibold uppercase tracking-wider text-blue-600">
                      {stage.step}
                    </span>
                    <h3 className="text-base font-semibold text-navy-900">{stage.title}</h3>
                  </div>
                  <p className="mt-1.5 text-sm text-slate-600 leading-relaxed">
                    {stage.description}
                  </p>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
