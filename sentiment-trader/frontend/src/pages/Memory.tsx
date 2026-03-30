import { useState, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { systemApi } from '../api/client';
import { useSymbol } from '../contexts/SymbolContext';

function ArchiveBrowser() {
  const [selectedDate, setSelectedDate] = useState<string | null>(null);

  const { data: archiveList } = useQuery({
    queryKey: ['memory-archive-list'],
    queryFn: () => systemApi.memoryArchive(),
  });

  const { data: archiveContent, isLoading: contentLoading } = useQuery({
    queryKey: ['memory-archive', selectedDate],
    queryFn: () => systemApi.memoryArchive(selectedDate!),
    enabled: !!selectedDate,
  });

  const files = (archiveList?.files ?? []) as string[];
  const content = archiveContent?.content as {
    date: string; total_chars: number; total_lines: number; total_entries: number; preview: string;
  } | null;

  if (files.length === 0) {
    return null;
  }

  return (
    <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
      <div className="flex items-center justify-between mb-3">
        <div className="label">Knowledge Archive</div>
        <div className="flex gap-2 items-center">
          <span className="text-[10px]" style={{ color: 'var(--text-muted)' }}>{files.length} snapshots</span>
          <select
            value={selectedDate ?? ''}
            onChange={(e) => setSelectedDate(e.target.value || null)}
            className="rounded px-2 py-1 text-[10px] mono"
            style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)', color: 'var(--text-secondary)' }}
          >
            <option value="">Select date...</option>
            {files.map((f) => (
              <option key={f} value={f}>{f}</option>
            ))}
          </select>
        </div>
      </div>

      {selectedDate && contentLoading && (
        <div className="animate-pulse h-32 rounded-lg" style={{ background: 'var(--bg-surface)' }} />
      )}

      {content && (
        <div>
          <div className="flex gap-4 mb-3 text-[10px] mono" style={{ color: 'var(--text-muted)' }}>
            <span>{content.total_entries} entries</span>
            <span>{content.total_lines} lines</span>
            <span>{(content.total_chars / 1000).toFixed(0)}k chars</span>
          </div>
          <div className="rounded-lg p-4 max-h-64 overflow-y-auto mono text-[10px] leading-relaxed"
            style={{ background: 'var(--bg-primary)', border: '1px solid var(--border-dim)', color: 'var(--text-muted)' }}>
            <pre className="whitespace-pre-wrap">{content.preview}</pre>
            {content.total_chars > 5000 && (
              <p className="mt-2 text-[10px] italic" style={{ color: 'var(--text-muted)' }}>
                ... showing first 5,000 of {content.total_chars.toLocaleString()} chars
              </p>
            )}
          </div>
        </div>
      )}

      {!selectedDate && (
        <p className="text-[10px]" style={{ color: 'var(--text-muted)' }}>
          Select a date to view the raw knowledge snapshot before consolidation.
        </p>
      )}
    </div>
  );
}

interface Episode {
  id: number;
  timeframe: string;
  action: string;
  confidence: number;
  score: number;
  reasoning: string;
  reflection: string;
  market_price: number | null;
  outcome: string;
  price_at_evaluation: number | null;
  created_at: string | null;
}

interface MemoryData {
  knowledge: string;
  episodes: Episode[];
  stats: {
    total_recommendations: number;
    evaluated: number;
    correct: number;
    incorrect: number;
    mixed: number;
    hit_rate: number;
  };
}

function timeAgo(dateStr: string): string {
  const seconds = Math.floor((Date.now() - new Date(dateStr).getTime()) / 1000);
  if (seconds < 60) return 'now';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

const actionColors: Record<string, string> = {
  LONG: 'var(--accent-green)',
  SHORT: 'var(--accent-red)',
  HOLD: 'var(--accent-amber)',
};

const outcomeStyle: Record<string, { color: string; bg: string }> = {
  correct: { color: 'var(--accent-green)', bg: 'rgba(16,185,129,0.1)' },
  incorrect: { color: 'var(--accent-red)', bg: 'rgba(239,68,68,0.1)' },
  mixed: { color: 'var(--accent-amber)', bg: 'rgba(245,158,11,0.1)' },
  pending: { color: 'var(--text-muted)', bg: 'var(--bg-surface)' },
};

const PAGE_SIZE = 10;

export function Memory() {
  const { symbol } = useSymbol();
  const [tfFilter, setTfFilter] = useState<string>('all');
  const [actionFilter, setActionFilter] = useState<string>('all');
  const [outcomeFilter, setOutcomeFilter] = useState<string>('all');
  const [page, setPage] = useState(0);

  const { data, isLoading } = useQuery<MemoryData>({
    queryKey: ['memory', symbol],
    queryFn: () => systemApi.memory(symbol),
    refetchInterval: 30_000,
  });

  const filtered = useMemo(() => {
    if (!data) return [];
    return data.episodes.filter((ep) => {
      if (tfFilter !== 'all' && ep.timeframe !== tfFilter) return false;
      if (actionFilter !== 'all' && ep.action !== actionFilter) return false;
      if (outcomeFilter !== 'all' && ep.outcome !== outcomeFilter) return false;
      return true;
    });
  }, [data, tfFilter, actionFilter, outcomeFilter]);

  const totalPages = Math.ceil(filtered.length / PAGE_SIZE);
  const pageEpisodes = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  // Reset page when filters change
  const updateFilter = (setter: (v: string) => void) => (v: string) => { setter(v); setPage(0); };

  if (isLoading) {
    return (
      <div className="space-y-5 fade-in">
        <h1 className="text-xl font-bold">AI Memory</h1>
        <div className="card p-6 h-64 animate-pulse" style={{ background: 'var(--bg-card)' }} />
      </div>
    );
  }

  if (!data) return null;
  const stats = data.stats;

  return (
    <div className="space-y-5 fade-in">
      <div>
        <h1 className="text-xl font-bold">AI Memory</h1>
        <p className="text-xs mt-1" style={{ color: 'var(--text-muted)' }}>
          Accumulated knowledge and past recommendation outcomes.
        </p>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        {[
          { label: 'Total Recs', value: stats.total_recommendations, color: 'var(--text-primary)' },
          { label: 'Evaluated', value: stats.evaluated, color: 'var(--accent-cyan)' },
          { label: 'Correct', value: stats.correct, color: 'var(--accent-green)' },
          { label: 'Incorrect', value: stats.incorrect, color: 'var(--accent-red)' },
          { label: 'Hit Rate', value: `${stats.hit_rate}%`, color: stats.hit_rate >= 50 ? 'var(--accent-green)' : 'var(--accent-red)' },
        ].map((s, i) => (
          <div key={i} className="card p-4" style={{ background: 'var(--bg-card)' }}>
            <div className="label mb-1">{s.label}</div>
            <div className="mono text-xl font-bold" style={{ color: s.color }}>{s.value}</div>
          </div>
        ))}
      </div>

      {/* Knowledge */}
      <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
        <div className="label mb-3">Accumulated Knowledge</div>
        {data.knowledge ? (
          <div className="rounded-lg p-4 max-h-80 overflow-y-auto mono text-[11px] leading-relaxed"
            style={{ background: 'var(--bg-primary)', border: '1px solid var(--border-dim)', color: 'var(--text-secondary)' }}>
            <pre className="whitespace-pre-wrap">{data.knowledge}</pre>
          </div>
        ) : (
          <p className="text-xs" style={{ color: 'var(--text-muted)' }}>No knowledge yet.</p>
        )}
      </div>

      {/* Knowledge Archive */}
      <ArchiveBrowser />

      {/* Episodes */}
      <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
        <div className="flex items-center justify-between mb-4">
          <div className="label">Episodic Memory</div>
          <div className="flex gap-2">
            {/* Timeframe filter */}
            <select value={tfFilter} onChange={(e) => updateFilter(setTfFilter)(e.target.value)}
              className="rounded px-2 py-1 text-[10px] mono"
              style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)', color: 'var(--text-secondary)' }}>
              <option value="all">All timeframes</option>
              <option value="short">Short</option>
              <option value="medium">Medium</option>
              <option value="long">Long</option>
            </select>
            {/* Action filter */}
            <select value={actionFilter} onChange={(e) => updateFilter(setActionFilter)(e.target.value)}
              className="rounded px-2 py-1 text-[10px] mono"
              style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)', color: 'var(--text-secondary)' }}>
              <option value="all">All actions</option>
              <option value="LONG">LONG</option>
              <option value="SHORT">SHORT</option>
              <option value="HOLD">HOLD</option>
            </select>
            {/* Outcome filter */}
            <select value={outcomeFilter} onChange={(e) => updateFilter(setOutcomeFilter)(e.target.value)}
              className="rounded px-2 py-1 text-[10px] mono"
              style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)', color: 'var(--text-secondary)' }}>
              <option value="all">All outcomes</option>
              <option value="correct">Correct</option>
              <option value="incorrect">Incorrect</option>
              <option value="mixed">Mixed</option>
              <option value="pending">Pending</option>
            </select>
          </div>
        </div>

        {/* Count */}
        <div className="text-[10px] mono mb-3" style={{ color: 'var(--text-muted)' }}>
          {filtered.length} episodes
          {filtered.length !== data.episodes.length && ` (filtered from ${data.episodes.length})`}
        </div>

        {pageEpisodes.length > 0 ? (
          <div className="space-y-2">
            {pageEpisodes.map((ep) => {
              const oc = outcomeStyle[ep.outcome] ?? outcomeStyle.pending;
              const priceChange = ep.market_price && ep.price_at_evaluation
                ? ((ep.price_at_evaluation - ep.market_price) / ep.market_price * 100)
                : null;

              return (
                <div key={ep.id} className="rounded-lg p-3" style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)' }}>
                  <div className="flex items-center justify-between mb-1.5">
                    <div className="flex items-center gap-2">
                      <span className="mono text-xs font-bold" style={{ color: actionColors[ep.action] ?? 'var(--text-muted)' }}>
                        {ep.action}
                      </span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded" style={{ background: 'var(--bg-card)', color: 'var(--text-muted)' }}>
                        {ep.timeframe}
                      </span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded font-medium" style={{ background: oc.bg, color: oc.color }}>
                        {ep.outcome}
                      </span>
                    </div>
                    <span className="text-[10px] mono" style={{ color: 'var(--text-muted)' }}>
                      {ep.created_at ? timeAgo(ep.created_at) : '—'}
                    </span>
                  </div>

                  <div className="flex gap-3 text-[10px] mono mb-1.5" style={{ color: 'var(--text-muted)' }}>
                    <span>score: {ep.score?.toFixed(2)}</span>
                    <span>conf: {(ep.confidence * 100).toFixed(0)}%</span>
                    {ep.market_price && <span>${ep.market_price.toLocaleString()}</span>}
                    {priceChange !== null && (
                      <span style={{ color: priceChange >= 0 ? 'var(--accent-green)' : 'var(--accent-red)' }}>
                        {priceChange >= 0 ? '+' : ''}{priceChange.toFixed(2)}%
                      </span>
                    )}
                  </div>

                  <p className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>{ep.reasoning}</p>
                  {ep.reflection && (
                    <p className="text-[10px] mt-1 italic" style={{ color: 'var(--text-muted)' }}>{ep.reflection}</p>
                  )}
                </div>
              );
            })}
          </div>
        ) : (
          <p className="text-xs py-4 text-center" style={{ color: 'var(--text-muted)' }}>No episodes match filters.</p>
        )}

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-center gap-2 mt-4">
            <button onClick={() => setPage((p) => Math.max(0, p - 1))} disabled={page === 0}
              className="card px-3 py-1.5 text-xs disabled:opacity-30"
              style={{ color: 'var(--text-secondary)' }}>
              Prev
            </button>
            <div className="flex gap-1">
              {Array.from({ length: totalPages }, (_, i) => (
                <button key={i} onClick={() => setPage(i)}
                  className="w-7 h-7 rounded text-xs font-medium"
                  style={{
                    background: page === i ? 'rgba(99,102,241,0.2)' : 'var(--bg-card)',
                    color: page === i ? '#a5b4fc' : 'var(--text-muted)',
                    border: page === i ? '1px solid rgba(99,102,241,0.3)' : '1px solid var(--border-dim)',
                  }}>
                  {i + 1}
                </button>
              )).slice(Math.max(0, page - 3), Math.min(totalPages, page + 4))}
            </div>
            <button onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))} disabled={page >= totalPages - 1}
              className="card px-3 py-1.5 text-xs disabled:opacity-30"
              style={{ color: 'var(--text-secondary)' }}>
              Next
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
