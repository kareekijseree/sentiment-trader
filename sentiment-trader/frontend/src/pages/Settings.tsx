import { useState, useEffect } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { systemApi } from '../api/client';

const JOB_LABELS: Record<string, { name: string; desc: string }> = {
  scrape: { name: 'Scraper', desc: 'Scrape TradingView ideas + chart images' },
  rec_short: { name: 'Rec Short-term', desc: 'Short-term recommendation (< 4H)' },
  rec_medium: { name: 'Rec Medium-term', desc: 'Medium-term recommendation (1D-3D)' },
  rec_long: { name: 'Rec Long-term', desc: 'Long-term recommendation (1W+)' },
  knowledge_consolidation: { name: 'Knowledge Consolidation', desc: 'Daily knowledge review and deduplication' },
};

function SymbolRow({ ticker, cfg, onToggle, onDelete }: {
  ticker: string;
  cfg: Record<string, unknown>;
  onToggle: { mutate: (v: { ticker: string; active: boolean }) => void };
  onDelete: { mutate: (v: string) => void };
}) {
  return (
    <div className="flex items-center justify-between py-2 px-3 rounded"
      style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)' }}>
      <div className="flex items-center gap-3">
        <span className="mono text-xs font-bold" style={{ color: 'var(--accent-cyan)' }}>{ticker}</span>
        <span className="text-xs" style={{ color: 'var(--text-secondary)' }}>{cfg.name as string}</span>
        <span className="text-[10px]" style={{ color: 'var(--text-muted)' }}>{cfg.exchange as string}</span>
      </div>
      <div className="flex items-center gap-2">
        <button
          onClick={() => onToggle.mutate({ ticker, active: !(cfg.active as boolean) })}
          className="text-[10px] px-2 py-1 rounded"
          style={{
            background: cfg.active ? 'rgba(16,185,129,0.1)' : 'var(--bg-card)',
            color: cfg.active ? 'var(--accent-green)' : 'var(--text-muted)',
            border: '1px solid var(--border-dim)',
          }}
        >
          {cfg.active ? 'Active' : 'Inactive'}
        </button>
        <button
          onClick={() => { if (confirm(`Remove ${ticker}?`)) onDelete.mutate(ticker); }}
          className="text-[10px] px-2 py-1 rounded"
          style={{ color: 'var(--accent-red)', background: 'rgba(239,68,68,0.1)' }}
        >
          Remove
        </button>
      </div>
    </div>
  );
}

export function Settings() {
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ['schedule'],
    queryFn: () => systemApi.getSchedule(),
  });

  const [edits, setEdits] = useState<Record<string, string>>({});
  const [saveStatus, setSaveStatus] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: (schedules: Record<string, string>) => systemApi.updateSchedule(schedules),
    onSuccess: (result) => {
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['jobs'] });
      setSaveStatus(result.error ? `Error: ${result.error}` : 'Schedules updated and applied (no restart needed)');
      setTimeout(() => setSaveStatus(null), 5000);
    },
    onError: () => setSaveStatus('Failed to update schedules'),
  });

  useEffect(() => {
    if (data?.schedules) {
      setEdits(data.schedules);
    }
  }, [data]);

  const handleSave = () => {
    mutation.mutate(edits);
  };

  const hasChanges = data?.schedules && JSON.stringify(edits) !== JSON.stringify(data.schedules);

  // Symbol management
  const symbolsQuery = useQuery({
    queryKey: ['symbols'],
    queryFn: () => systemApi.symbols(),
  });

  const [newTicker, setNewTicker] = useState('');
  const [newName, setNewName] = useState('');
  const [newType, setNewType] = useState<'crypto' | 'stock'>('crypto');
  const [newExchange, setNewExchange] = useState('');

  const addSymbolMut = useMutation({
    mutationFn: () => systemApi.addSymbol({
      ticker: newTicker.toUpperCase(),
      name: newName,
      type: newType,
      exchange: newExchange || (newType === 'crypto' ? 'BINANCE' : 'NASDAQ'),
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['symbols'] });
      setNewTicker(''); setNewName(''); setNewExchange('');
    },
  });

  const toggleSymbol = useMutation({
    mutationFn: ({ ticker, active }: { ticker: string; active: boolean }) =>
      systemApi.updateSymbol(ticker, { active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['symbols'] }),
  });

  const deleteSymbolMut = useMutation({
    mutationFn: (ticker: string) => systemApi.deleteSymbol(ticker),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['symbols'] }),
  });

  const symbolEntries = Object.entries(symbolsQuery.data ?? {}) as [string, Record<string, unknown>][];
  const cryptoSymbols = symbolEntries.filter(([_, cfg]) => cfg.type === 'crypto');
  const stockSymbols = symbolEntries.filter(([_, cfg]) => cfg.type === 'stock');

  return (
    <div className="space-y-5 fade-in">
      <h1 className="text-xl font-bold">Settings</h1>

      {/* Symbol Management */}
      <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
        <div className="label mb-4">Symbols</div>

        {/* Crypto */}
        {cryptoSymbols.length > 0 && (
          <div className="mb-4">
            <div className="flex items-center gap-2 mb-2">
              <span className="text-[10px] px-2 py-0.5 rounded font-semibold" style={{ background: 'rgba(99,102,241,0.15)', color: '#a5b4fc' }}>CRYPTO</span>
              <span className="text-[10px]" style={{ color: 'var(--text-muted)' }}>{cryptoSymbols.length} assets</span>
            </div>
            <div className="space-y-1.5">
              {cryptoSymbols.map(([ticker, cfg]) => (
                <SymbolRow key={ticker} ticker={ticker} cfg={cfg} onToggle={toggleSymbol} onDelete={deleteSymbolMut} />
              ))}
            </div>
          </div>
        )}

        {/* Stocks */}
        {stockSymbols.length > 0 && (
          <div className="mb-4">
            <div className="flex items-center gap-2 mb-2">
              <span className="text-[10px] px-2 py-0.5 rounded font-semibold" style={{ background: 'rgba(245,158,11,0.15)', color: 'var(--accent-amber)' }}>STOCKS</span>
              <span className="text-[10px]" style={{ color: 'var(--text-muted)' }}>{stockSymbols.length} assets</span>
            </div>
            <div className="space-y-1.5">
              {stockSymbols.map(([ticker, cfg]) => (
                <SymbolRow key={ticker} ticker={ticker} cfg={cfg} onToggle={toggleSymbol} onDelete={deleteSymbolMut} />
              ))}
            </div>
          </div>
        )}

        {/* Add new symbol */}
        <div className="p-3 rounded" style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)' }}>
          <div className="label mb-2">Add Symbol</div>
          <div className="flex gap-2 flex-wrap">
            <input
              placeholder="Ticker (e.g. ETHUSD or TSLA)"
              value={newTicker}
              onChange={(e) => setNewTicker(e.target.value)}
              className="mono text-[11px] px-2 py-1.5 rounded flex-1 min-w-[120px]"
              style={{ background: 'var(--bg-card)', border: '1px solid var(--border-dim)', color: 'var(--text-primary)' }}
            />
            <input
              placeholder="Name (e.g. Ethereum)"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="text-[11px] px-2 py-1.5 rounded flex-1 min-w-[120px]"
              style={{ background: 'var(--bg-card)', border: '1px solid var(--border-dim)', color: 'var(--text-primary)' }}
            />
            <select
              value={newType}
              onChange={(e) => setNewType(e.target.value as 'crypto' | 'stock')}
              className="text-[11px] px-2 py-1.5 rounded"
              style={{ background: 'var(--bg-card)', border: '1px solid var(--border-dim)', color: 'var(--text-primary)' }}
            >
              <option value="crypto">Crypto</option>
              <option value="stock">Stock</option>
            </select>
            <input
              placeholder="Exchange"
              value={newExchange}
              onChange={(e) => setNewExchange(e.target.value)}
              className="mono text-[11px] px-2 py-1.5 rounded w-24"
              style={{ background: 'var(--bg-card)', border: '1px solid var(--border-dim)', color: 'var(--text-primary)' }}
            />
            <button
              onClick={() => addSymbolMut.mutate()}
              disabled={!newTicker || !newName || addSymbolMut.isPending}
              className="px-3 py-1.5 rounded text-xs font-medium disabled:opacity-30"
              style={{ background: 'rgba(99,102,241,0.2)', color: '#a5b4fc', border: '1px solid var(--border-dim)' }}
            >
              {addSymbolMut.isPending ? 'Adding...' : 'Add'}
            </button>
          </div>
        </div>
      </div>

      {/* Job Schedules */}
      <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="label mb-1">Job Schedules (Cron)</div>
            <p className="text-[10px]" style={{ color: 'var(--text-muted)' }}>
              Format: minute hour day month weekday (UTC). Changes apply immediately — no restart needed.
            </p>
          </div>
          <button
            onClick={handleSave}
            disabled={!hasChanges || mutation.isPending}
            className="px-4 py-1.5 rounded text-xs font-medium transition-colors disabled:opacity-30"
            style={{
              background: hasChanges ? 'rgba(99,102,241,0.2)' : 'var(--bg-surface)',
              color: hasChanges ? '#a5b4fc' : 'var(--text-muted)',
              border: '1px solid var(--border-dim)',
            }}
          >
            {mutation.isPending ? 'Saving...' : 'Save & Apply'}
          </button>
        </div>

        {saveStatus && (
          <div className="mb-4 p-2 rounded text-[10px]" style={{
            background: saveStatus.includes('Error') ? 'rgba(239,68,68,0.1)' : 'rgba(16,185,129,0.1)',
            color: saveStatus.includes('Error') ? 'var(--accent-red)' : 'var(--accent-green)',
          }}>
            {saveStatus}
          </div>
        )}

        <div className="space-y-3">
          {Object.entries(JOB_LABELS).map(([key, label]) => (
            <div key={key} className="flex items-center gap-4 py-2" style={{ borderBottom: '1px solid var(--border-dim)' }}>
              <div className="flex-1 min-w-0">
                <div className="text-xs font-medium" style={{ color: 'var(--text-primary)' }}>{label.name}</div>
                <div className="text-[10px]" style={{ color: 'var(--text-muted)' }}>{label.desc}</div>
              </div>
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={edits[key] ?? ''}
                  onChange={(e) => setEdits({ ...edits, [key]: e.target.value })}
                  className="mono text-[11px] px-2 py-1 rounded w-52"
                  style={{
                    background: 'var(--bg-surface)',
                    border: '1px solid var(--border-dim)',
                    color: 'var(--text-primary)',
                  }}
                />
                {data?.defaults?.[key] && edits[key] !== data.defaults[key] && (
                  <button
                    onClick={() => setEdits({ ...edits, [key]: data.defaults[key] })}
                    className="text-[9px]"
                    style={{ color: 'var(--text-muted)' }}
                    title={`Default: ${data.defaults[key]}`}
                  >
                    reset
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>

        <div className="mt-4 p-3 rounded" style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)' }}>
          <div className="label mb-2">Cron Reference</div>
          <div className="grid grid-cols-2 gap-x-6 gap-y-1 text-[10px] mono" style={{ color: 'var(--text-muted)' }}>
            <span>*/5 * * * * = every 5 min</span>
            <span>0 * * * * = every hour at :00</span>
            <span>0,30 * * * * = :00 and :30</span>
            <span>5,35 * * * * = :05 and :35</span>
            <span>0 4,8,12,16,20,0 * * * = 6x/day</span>
            <span>0 3,15 * * * = 2x/day</span>
          </div>
          <div className="text-[9px] mt-2" style={{ color: 'var(--text-muted)' }}>
            All times in UTC. Pacific Time = UTC - 7 (summer) / UTC - 8 (winter)
          </div>
        </div>
      </div>

      {/* Data Sources */}
      <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
        <div className="label mb-3">Data Sources</div>
        <div className="space-y-2 text-xs">
          {[
            { name: 'TradingView Ideas', status: 'Active', color: 'var(--accent-green)' },
            { name: 'CoinGecko Prices', status: 'Active', color: 'var(--accent-green)' },
            { name: 'Fear & Greed Index', status: 'Active', color: 'var(--accent-green)' },
            { name: 'Claude Sonnet (Analysis)', status: 'Active', color: 'var(--accent-green)' },
            { name: 'Claude Opus (Recommendations)', status: 'Active', color: 'var(--accent-green)' },
            { name: 'Telegram Notifications', status: 'Active', color: 'var(--accent-green)' },
          ].map((source, i) => (
            <div key={i} className="flex justify-between">
              <span style={{ color: 'var(--text-secondary)' }}>{source.name}</span>
              <span style={{ color: source.color }}>{source.status}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
