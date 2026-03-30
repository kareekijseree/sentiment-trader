import { useFearGreed } from '../api/hooks';
import { useSymbol } from '../contexts/SymbolContext';

function getColor(value: number): string {
  if (value <= 25) return 'var(--accent-red)';
  if (value <= 45) return '#f97316';
  if (value <= 55) return 'var(--accent-amber)';
  if (value <= 75) return '#84cc16';
  return 'var(--accent-green)';
}

export function FearGreedGauge() {
  const { symbol } = useSymbol();
  const { data, isLoading } = useFearGreed(symbol);

  if (isLoading) {
    return <div className="card p-5 h-[160px] animate-pulse" style={{ background: 'var(--bg-card)' }} />;
  }

  const value = data?.current?.value ?? 0;
  const label = data?.current?.label ?? 'Unknown';
  const color = getColor(value);

  return (
    <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
      <div className="label mb-3">{data?.source === 'VIX' ? 'Market Volatility (VIX)' : 'Fear & Greed Index'}</div>
      <div className="flex items-center gap-4 mb-4">
        <div className="mono text-3xl font-bold" style={{ color }}>{value}</div>
        <div>
          <div className="text-xs font-semibold" style={{ color }}>{label}</div>
          <div className="text-[10px]" style={{ color: 'var(--text-muted)' }}>out of 100</div>
        </div>
      </div>
      <div className="relative">
        <div className="h-2 rounded-full" style={{
          background: 'linear-gradient(to right, var(--accent-red), #f97316, var(--accent-amber), #84cc16, var(--accent-green))',
        }} />
        <div className="absolute top-0 w-0.5 h-2 bg-white rounded-full" style={{ left: `${value}%`, transform: 'translateX(-50%)' }} />
      </div>
      <div className="flex justify-between mt-1">
        <span className="text-[9px] mono text-red-400/60">FEAR</span>
        <span className="text-[9px] mono text-emerald-400/60">GREED</span>
      </div>
    </div>
  );
}
