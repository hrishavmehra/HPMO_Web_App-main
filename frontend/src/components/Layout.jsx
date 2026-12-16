import React, { useState } from 'react';
import {
  Activity,
  BarChart3,
  Cpu,
  Database,
  ExternalLink,
  Info,
  LayoutDashboard,
  Loader2,
  Menu,
  RefreshCw,
  SlidersHorizontal,
  X,
} from 'lucide-react';

import { API_DOCS_URL } from '../api/client';

const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'recommend', label: 'New Memory Recommendation', icon: SlidersHorizontal },
  { id: 'jobs', label: 'Historical Jobs', icon: Database },
  { id: 'analytics', label: 'Analytics', icon: BarChart3 },
  { id: 'about', label: 'About HPMO', icon: Info },
];

export default function Layout({
  activePage,
  onNavigate,
  health,
  wakingUp = false,
  onRefreshHealth,
  children,
}) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const isHealthy = health?.status === 'healthy';
  const isUnreachable = health?.status === 'unreachable';
  const chromaOk = health?.chromadb_connected;

  const statusBadge = wakingUp
    ? {
        dot: 'bg-blue-500 animate-pulse',
        text: 'Waking up backend...',
        cls: 'bg-blue-50 text-blue-700 border-blue-200',
      }
    : !health
    ? { dot: 'bg-slate-400', text: 'Checking status...', cls: 'bg-slate-100 text-slate-600 border-slate-200' }
    : isHealthy
    ? {
        dot: 'bg-emerald-500',
        text: `Operational · ${health.indexed_records.toLocaleString()} KB Jobs`,
        cls: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      }
    : chromaOk
    ? {
        dot: 'bg-amber-500',
        text: `Degraded · LLM Unconfigured`,
        cls: 'bg-amber-50 text-amber-700 border-amber-200',
      }
    : isUnreachable
    ? {
        dot: 'bg-rose-500',
        text: 'Backend Unreachable',
        cls: 'bg-rose-50 text-rose-700 border-rose-200',
      }
    : {
        dot: 'bg-rose-500',
        text: 'Knowledge Base Disconnected',
        cls: 'bg-rose-50 text-rose-700 border-rose-200',
      };

  const renderNavLinks = () => (
    <nav className="flex-1 px-3 py-4 space-y-1">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const isActive =
          activePage === item.id ||
          (activePage === 'results' && item.id === 'recommend');
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => {
              onNavigate(item.id);
              setMobileOpen(false);
            }}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-colors text-left ${
              isActive
                ? 'bg-blue-600 text-white shadow-sm'
                : 'text-slate-300 hover:bg-navy-800 hover:text-white'
            }`}
          >
            <Icon className="w-4 h-4 shrink-0" />
            <span className="truncate">{item.label}</span>
          </button>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Desktop Persistent Sidebar */}
      <aside className="hidden lg:flex lg:flex-col lg:w-64 lg:fixed lg:inset-y-0 bg-navy-900 text-white border-r border-navy-800">
        <div className="h-16 px-5 flex items-center gap-3 border-b border-navy-800">
          <div className="w-9 h-9 rounded-lg bg-blue-600 flex items-center justify-center shadow-sm">
            <Cpu className="w-5 h-5 text-white" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-wide text-white">HPMO</p>
            <p className="text-[11px] text-slate-400">HPC Memory Optimization</p>
          </div>
        </div>

        {renderNavLinks()}

        <div className="p-4 border-t border-navy-800 text-xs text-slate-400 space-y-1.5">
          <div className="flex items-center justify-between">
            <span>Vector Store</span>
            <span className="font-mono text-slate-200">
              {health?.collection_name || 'hpmo_jobs_pilot_1000'}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span>LLM Engine</span>
            <span className="font-mono text-slate-200 truncate max-w-[130px]">
              {health?.llm_model || 'Configured via .env'}
            </span>
          </div>
        </div>
      </aside>

      {/* Mobile Sidebar Overlay */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-navy-950/60"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative w-72 max-w-full bg-navy-900 text-white flex flex-col z-10">
            <div className="h-16 px-5 flex items-center justify-between border-b border-navy-800">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center">
                  <Cpu className="w-4 h-4 text-white" />
                </div>
                <span className="font-bold text-sm">HPMO Platform</span>
              </div>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="p-1 text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            {renderNavLinks()}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 lg:pl-64 flex flex-col min-w-0">
        {/* Top Navigation Bar */}
        <header className="sticky top-0 z-30 h-16 bg-white/95 backdrop-blur border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="flex items-center gap-2 lg:hidden">
              <Cpu className="w-5 h-5 text-blue-600" />
              <span className="font-bold text-navy-900 text-sm">HPMO</span>
            </div>
            <div className="hidden sm:flex items-center gap-2 text-xs text-slate-500">
              <Activity className="w-4 h-4 text-blue-600" />
              <span className="font-medium text-slate-700">
                RAG + LLM Slurm Allocation Advisor
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div
              className={`hidden md:inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-medium border ${statusBadge.cls}`}
              title={health?.message || 'Backend status'}
            >
              <span className={`w-2 h-2 rounded-full ${statusBadge.dot}`} />
              <span>{statusBadge.text}</span>
            </div>

            <button
              type="button"
              onClick={onRefreshHealth}
              className="p-2 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100 transition-colors"
              title="Refresh system health"
            >
              <RefreshCw className="w-4 h-4" />
            </button>

            <a
              href={API_DOCS_URL}
              target="_blank"
              rel="noreferrer"
              className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors"
            >
              API Docs
              <ExternalLink className="w-3.5 h-3.5" />
            </a>

            <button
              type="button"
              onClick={() => onNavigate('recommend')}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700 transition-colors shadow-sm"
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              <span>Optimize Job</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          {wakingUp && (
            <div className="mb-4 flex items-center gap-3 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs sm:text-sm text-blue-800 shadow-sm">
              <Loader2 className="w-4 h-4 animate-spin text-blue-600 shrink-0" />
              <span>
                Waking up the HPMO cloud backend service (free-tier cold starts typically take 30–60 seconds)...
              </span>
            </div>
          )}
          {children}
        </main>
      </div>
    </div>
  );
}
