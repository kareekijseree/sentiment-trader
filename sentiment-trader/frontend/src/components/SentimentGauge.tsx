import type { AggregatedSentiment } from '../types';

interface Props {
  sentiment: AggregatedSentiment | null | undefined;
  isLoading: boolean;
}

function getColor(score: number): string {
  if (score <= -0.4) return 'var(--accent-red)';
  if (score <= -0.15) return '#f97316';
  if (score <= 0.15) return 'var(--accent-amber)';
  if (score <= 0.4) return '#84cc16';
  return 'var(--accent-green)';
}

function getLabel(sentiment: string): string {
  const labels: Record<string, string> = {
    bullish: 'Bullish',
    bearish: 'Bearish',
    neutral: 'Neutral',
  };
  return labels[sentiment] ?? 'Unknown';
}

export function SentimentGauge({ sentiment, isLoading }: Props) {
  if (isLoading) {
    return <div className="card p-5 h-[160px] animate-pulse" style={{ background: 'var(--bg-card)' }} />;
  }

  if (!sentiment) {
    return (
      <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
        <div className="label mb-2">Community Sentiment</div>
        <p className="text-sm" style={{ color: 'var(--text-muted)' }}>No data yet</p>
      </div>
    );
  }

  // Map score from -1..+1 to 0..100
  const value = Math.round(((sentiment.overall_score + 1) / 2) * 100);
  const color = getColor(sentiment.overall_score);
  const label = getLabel(sentiment.overall_sentiment);

  return (
    <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
      <div className="label mb-3">Community Sentiment</div>
      <div className="flex items-center gap-4 mb-4">
        <div className="mono text-3xl font-bold" style={{ color }}>{value}</div>
        <div>
          <div className="text-xs font-semibold" style={{ color }}>{label}</div>
          <div className="text-[10px]" style={{ color: 'var(--text-muted)' }}>
            {sentiment.total_analyses} analyses
          </div>
        </div>
      </div>
      <div className="relative">
        <div className="h-2 rounded-full" style={{
          background: 'linear-gradient(to right, var(--accent-red), #f97316, var(--accent-amber), #84cc16, var(--accent-green))',
        }} />
        <div className="absolute top-0 w-0.5 h-2 bg-white rounded-full" style={{ left: `${value}%`, transform: 'translateX(-50%)' }} />
      </div>
      <div className="flex justify-between mt-1">
        <span className="text-[9px] mono text-red-400/60">BEAR</span>
        <span className="text-[9px] mono text-emerald-400/60">BULL</span>
      </div>
    </div>
  );
}
