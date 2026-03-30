import { useState } from 'react';
import { IdeaCard } from '../components/IdeaCard';
import { useIdeas } from '../api/hooks';
import { useSymbol } from '../contexts/SymbolContext';

const PAGE_SIZE = 20;

export function Ideas() {
  const { symbol } = useSymbol();
  const [sort, setSort] = useState<'recent' | 'hot'>('recent');
  const [page, setPage] = useState(0);

  const { data, isLoading } = useIdeas({
    symbol, sort, limit: PAGE_SIZE, offset: page * PAGE_SIZE,
  });

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.ceil(total / PAGE_SIZE);

  return (
    <div className="space-y-5 fade-in">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Ideas</h1>
        <div className="flex gap-2 items-center">
          <div className="flex rounded overflow-hidden" style={{ border: '1px solid var(--border-dim)' }}>
            {(['recent', 'hot'] as const).map((s) => (
              <button
                key={s}
                onClick={() => { setSort(s); setPage(0); }}
                className="px-3 py-1.5 text-xs font-medium transition-colors capitalize"
                style={{
                  background: sort === s ? 'rgba(99,102,241,0.15)' : 'var(--bg-card)',
                  color: sort === s ? '#a5b4fc' : 'var(--text-muted)',
                }}
              >
                {s}
              </button>
            ))}
          </div>
        </div>
      </div>

      {total > 0 && (
        <div className="text-[10px] mono" style={{ color: 'var(--text-muted)' }}>
          {total} ideas — showing {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, total)}
        </div>
      )}

      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div key={i} className="card p-4 h-28 animate-pulse" style={{ background: 'var(--bg-card)' }} />
          ))}
        </div>
      ) : items.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {items.map((idea) => <IdeaCard key={idea.id} idea={idea} />)}
        </div>
      ) : (
        <p className="text-sm" style={{ color: 'var(--text-muted)' }}>No ideas for {symbol}.</p>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-2">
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
  );
}
