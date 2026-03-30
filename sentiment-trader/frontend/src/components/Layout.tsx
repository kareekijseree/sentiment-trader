import { useState } from 'react';
import { Link, Outlet, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { systemApi } from '../api/client';
import { useSymbol } from '../contexts/SymbolContext';

function timeAgo(dateStr: string): string {
  const seconds = Math.floor((Date.now() - new Date(dateStr).getTime()) / 1000);
  if (seconds < 60) return 'just now';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  return `${hours}h ago`;
}

const navItems = [
  { path: '/', label: 'Dashboard', icon: '◈' },
  { path: '/ideas', label: 'Ideas', icon: '◇' },
  { path: '/memory', label: 'Memory', icon: '◎' },
  { path: '/jobs', label: 'Jobs', icon: '⟳' },
  { path: '/costs', label: 'Costs', icon: '◆' },
  { path: '/agent', label: 'Agent', icon: '◈' },
  { path: '/settings', label: 'Settings', icon: '⚙' },
];

export function Layout() {
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const { symbol, setSymbol, activeSymbols, symbols } = useSymbol();
  const { data: health } = useQuery({
    queryKey: ['health'],
    queryFn: () => systemApi.health(),
    refetchInterval: 30_000,
  });

  return (
    <div className="min-h-screen" style={{ background: 'var(--bg-primary)' }}>
      {/* Top bar */}
      <nav className="border-b sticky top-0 z-50" style={{ background: 'var(--bg-card)', borderColor: 'var(--border-dim)' }}>
        <div className="max-w-[1400px] mx-auto px-4 md:px-6">
          <div className="flex items-center justify-between h-12">
            {/* Logo */}
            <div className="flex items-center gap-1">
              <Link to="/" className="flex items-center gap-2 mr-4 md:mr-6" onClick={() => setMenuOpen(false)}>
                <img src="/logo.png" alt="Cortex AI" className="w-7 h-7 rounded" />
                <span className="font-bold text-sm tracking-tight" style={{ color: 'var(--text-primary)' }}>
                  Cortex<span className="text-indigo-400"> AI</span>
                </span>
              </Link>

              {/* Symbol selector */}
              {activeSymbols.length > 0 && (
                <select
                  value={symbol}
                  onChange={(e) => setSymbol(e.target.value)}
                  className="mr-3 rounded px-2 py-1 text-xs mono"
                  style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)', color: 'var(--accent-cyan)' }}
                >
                  {activeSymbols.map((s) => (
                    <option key={s} value={s}>{symbols[s]?.name || s}</option>
                  ))}
                </select>
              )}

              {/* Desktop nav */}
              <div className="hidden md:flex items-center gap-1">
                {navItems.map((item) => {
                  const active = location.pathname === item.path;
                  return (
                    <Link
                      key={item.path}
                      to={item.path}
                      className={`px-3 py-1.5 rounded text-xs font-medium transition-all ${
                        active
                          ? 'text-indigo-300 bg-indigo-500/10 border border-indigo-500/20'
                          : 'text-gray-500 hover:text-gray-300 border border-transparent'
                      }`}
                    >
                      {item.label}
                    </Link>
                  );
                })}
              </div>
            </div>

            <div className="flex items-center gap-3">
              {/* Status — hide on small screens */}
              {health && (
                <div className="hidden sm:flex items-center gap-3 text-[10px] mono" style={{ color: 'var(--text-muted)' }}>
                  <span>{health.total_ideas} ideas</span>
                  {health.last_scrape_at && (
                    <span className="hidden lg:inline">scraped {timeAgo(health.last_scrape_at)}</span>
                  )}
                  <div className="flex items-center gap-1.5">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 pulse-live" />
                    <span className="text-emerald-500">live</span>
                  </div>
                </div>
              )}

              {/* Mobile hamburger */}
              <button
                onClick={() => setMenuOpen(!menuOpen)}
                className="md:hidden flex flex-col gap-1 p-1.5"
              >
                <span className={`block w-4 h-0.5 transition-all ${menuOpen ? 'rotate-45 translate-y-1.5' : ''}`} style={{ background: 'var(--text-secondary)' }} />
                <span className={`block w-4 h-0.5 transition-all ${menuOpen ? 'opacity-0' : ''}`} style={{ background: 'var(--text-secondary)' }} />
                <span className={`block w-4 h-0.5 transition-all ${menuOpen ? '-rotate-45 -translate-y-1.5' : ''}`} style={{ background: 'var(--text-secondary)' }} />
              </button>
            </div>
          </div>
        </div>

        {/* Mobile dropdown menu */}
        {menuOpen && (
          <div className="md:hidden border-t" style={{ background: 'var(--bg-card)', borderColor: 'var(--border-dim)' }}>
            <div className="max-w-[1400px] mx-auto px-4 py-2 space-y-1">
              {navItems.map((item) => {
                const active = location.pathname === item.path;
                return (
                  <Link
                    key={item.path}
                    to={item.path}
                    onClick={() => setMenuOpen(false)}
                    className={`flex items-center gap-3 px-3 py-2.5 rounded text-sm font-medium transition-all ${
                      active
                        ? 'text-indigo-300 bg-indigo-500/10'
                        : 'text-gray-400'
                    }`}
                  >
                    <span className="text-base">{item.icon}</span>
                    {item.label}
                  </Link>
                );
              })}
              {health && (
                <div className="flex items-center gap-3 px-3 py-2 text-[10px] mono" style={{ color: 'var(--text-muted)', borderTop: '1px solid var(--border-dim)' }}>
                  <span>{health.total_ideas} ideas</span>
                  {health.last_scrape_at && <span>scraped {timeAgo(health.last_scrape_at)}</span>}
                  <div className="flex items-center gap-1.5">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 pulse-live" />
                    <span className="text-emerald-500">live</span>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </nav>

      <main className="max-w-[1400px] mx-auto px-4 md:px-6 py-5 fade-in">
        <Outlet />
      </main>
    </div>
  );
}
