import type { MarketData } from '../types';
import { useOhlc } from '../api/hooks';

interface Props {
  market: MarketData | null | undefined;
  isLoading: boolean;
}

export function PriceDisplay({ market, isLoading }: Props) {
  const { data: ohlcData } = useOhlc(market?.symbol, 1);

  if (isLoading) {
    return <div className="card p-5 h-[160px] animate-pulse" style={{ background: 'var(--bg-card)' }} />;
  }

  if (!market || market.price === 0) {
    return (
      <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
        <div className="label mb-2">Market Data</div>
        <p className="text-sm" style={{ color: 'var(--text-muted)' }}>Connecting...</p>
      </div>
    );
  }

  const candles = ohlcData?.candles ?? [];
  const high24h = candles.length > 0 ? Math.max(...candles.map((c) => c.high)) : 0;
  const low24h = candles.length > 0 ? Math.min(...candles.map((c) => c.low)) : 0;
  const isPositive = market.price_change_pct_24h >= 0;

  return (
    <div className="card p-5 glow-cyan" style={{ background: 'var(--bg-card)' }}>
      <div className="flex items-center justify-between mb-3">
        <div className="label">{market.symbol}</div>
        <div className={`text-xs font-semibold mono px-2 py-0.5 rounded ${
          isPositive ? 'text-emerald-400 bg-emerald-500/10' : 'text-red-400 bg-red-500/10'
        }`}>
          {isPositive ? '+' : ''}{market.price_change_pct_24h.toFixed(2)}%
        </div>
      </div>
      <div className="mono text-2xl font-bold tracking-tight mb-3" style={{ color: 'var(--accent-cyan)' }}>
        ${market.price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
      </div>
      <div className="grid grid-cols-3 gap-3">
        <div>
          <div className="label mb-0.5">24h High</div>
          <div className="mono text-xs text-emerald-400/80">{high24h > 0 ? `$${high24h.toLocaleString()}` : '—'}</div>
        </div>
        <div>
          <div className="label mb-0.5">24h Low</div>
          <div className="mono text-xs text-red-400/80">{low24h > 0 ? `$${low24h.toLocaleString()}` : '—'}</div>
        </div>
        <div>
          <div className="label mb-0.5">Volume</div>
          <div className="mono text-xs" style={{ color: 'var(--text-secondary)' }}>${(market.volume_24h / 1e9).toFixed(2)}B</div>
        </div>
      </div>
    </div>
  );
}
