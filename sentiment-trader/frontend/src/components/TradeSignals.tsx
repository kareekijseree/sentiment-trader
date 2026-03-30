import { useQuery } from '@tanstack/react-query';
import axios from 'axios';

const api = axios.create({ baseURL: '/api/v1' });

interface TradeSetup {
  entry_zone?: string | null;
  stop_loss?: string | null;
  take_profit?: string[];
  risk_reward?: string | null;
  confirmations?: string[];
  invalidation?: string | null;
  notes?: string | null;
}

interface Signal {
  action: string;
  confidence: number;
  score: number;
  reasoning: string;
  trade_setup: TradeSetup;
  supporting_factors: string[];
  risk_factors: string[];
  reflection: string;
  market_price: number | null;
  ideas_count: number;
  invalidated_count: number;
  created_at: string | null;
}

interface SignalsData {
  short: Signal | null;
  medium: Signal | null;
  long: Signal | null;
}

function timeAgo(dateStr: string): string {
  const seconds = Math.floor((Date.now() - new Date(dateStr).getTime()) / 1000);
  if (seconds < 60) return 'just now';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  return `${Math.floor(minutes / 60)}h ago`;
}

const actionStyle: Record<string, { color: string; glow: string; bar: string; arrow: string }> = {
  LONG: { color: 'var(--accent-green)', glow: 'glow-green', bar: 'bg-emerald-500', arrow: '▲' },
  SHORT: { color: 'var(--accent-red)', glow: 'glow-red', bar: 'bg-red-500', arrow: '▼' },
  HOLD: { color: 'var(--accent-amber)', glow: 'glow-amber', bar: 'bg-amber-500', arrow: '●' },
};

function SignalCard({ label, sub, signal }: { label: string; sub: string; signal: Signal | null }) {
  if (!signal) {
    return (
      <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
        <div className="label">{label}</div>
        <div className="text-[10px] mb-4" style={{ color: 'var(--text-muted)' }}>{sub}</div>
        <div className="text-center py-8 text-xs" style={{ color: 'var(--text-muted)' }}>Generating...</div>
      </div>
    );
  }

  const s = actionStyle[signal.action] ?? actionStyle.HOLD;
  const setup = signal.trade_setup ?? {};
  const validTargets = (setup.take_profit ?? []).filter((t) => t && t.trim());
  const hasSetup = setup.entry_zone || setup.stop_loss || validTargets.length > 0;

  return (
    <div className={`card p-5 ${s.glow}`} style={{ background: 'var(--bg-card)' }}>
      {/* Header */}
      <div className="flex items-center justify-between mb-2">
        <div>
          <div className="label">{label}</div>
          <div className="text-[10px]" style={{ color: 'var(--text-muted)' }}>{sub}</div>
        </div>
        {signal.created_at && (
          <span className="text-[10px] mono" style={{ color: 'var(--text-muted)' }}>{timeAgo(signal.created_at)}</span>
        )}
      </div>

      {/* Action + Score + Bias */}
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-baseline gap-2">
          <span className="text-xl font-extrabold" style={{ color: s.color }}>{s.arrow} {signal.action}</span>
          <span className="mono text-xs" style={{ color: s.color }}>
            {signal.score > 0 ? '+' : ''}{signal.score.toFixed(2)}
          </span>
          {signal.action === 'HOLD' && signal.score !== 0 && (
            <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded" style={{
              color: signal.score > 0 ? 'var(--accent-green)' : 'var(--accent-red)',
              background: signal.score > 0 ? 'rgba(16,185,129,0.1)' : 'rgba(239,68,68,0.1)',
            }}>
              {signal.score > 0 ? '▲ Leaning LONG' : '▼ Leaning SHORT'}
            </span>
          )}
        </div>
        <div className="text-right">
          <div className="text-[10px]" style={{ color: 'var(--text-muted)' }}>Confidence</div>
          <div className="mono text-xs font-bold" style={{ color: 'var(--text-primary)' }}>{(signal.confidence * 100).toFixed(0)}%</div>
        </div>
      </div>

      {/* Confidence bar */}
      <div className="h-1 rounded-full mb-3" style={{ background: 'var(--bg-surface)' }}>
        <div className={`h-1 rounded-full ${s.bar}`} style={{ width: `${signal.confidence * 100}%` }} />
      </div>

      {/* Reasoning */}
      <p className="text-[11px] leading-relaxed mb-3" style={{ color: 'var(--text-secondary)' }}>{signal.reasoning}</p>

      {/* Trade Setup */}
      {hasSetup && (
        <div className="rounded-lg p-3 mb-3" style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)' }}>
          <div className="grid grid-cols-3 gap-2 text-[10px]">
            {setup.entry_zone && (
              <div>
                <div className="label mb-0.5">Entry</div>
                <div className="mono text-xs" style={{ color: 'var(--text-primary)' }}>${setup.entry_zone}</div>
              </div>
            )}
            {setup.stop_loss && (
              <div>
                <div className="label mb-0.5" style={{ color: 'rgba(239,68,68,0.6)' }}>Stop Loss</div>
                <div className="mono text-xs" style={{ color: 'var(--text-primary)' }}>${setup.stop_loss}</div>
              </div>
            )}
            {setup.risk_reward && (
              <div>
                <div className="label mb-0.5">R:R</div>
                <div className="mono text-xs" style={{ color: 'var(--accent-cyan)' }}>{setup.risk_reward}</div>
              </div>
            )}
          </div>
          {validTargets.length > 0 && (
            <div className="mt-2">
              <div className="label mb-1">Targets</div>
              <div className="flex gap-1.5">
                {validTargets.map((tp, i) => (
                  <span key={i} className="mono text-[10px] px-1.5 py-0.5 rounded" style={{ color: 'var(--accent-green)', background: 'rgba(16,185,129,0.08)' }}>
                    ${tp}
                  </span>
                ))}
              </div>
            </div>
          )}
          {setup.confirmations && setup.confirmations.length > 0 && (
            <div className="mt-2 space-y-0.5">
              <div className="label mb-0.5">Confirmations</div>
              {setup.confirmations.map((c, i) => (
                <div key={i} className="text-[10px] flex items-start gap-1" style={{ color: 'var(--accent-amber)' }}>
                  <span className="shrink-0 mt-px">▸</span>{c}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* HOLD notes */}
      {signal.action === 'HOLD' && !hasSetup && setup.notes && (
        <div className="rounded-lg p-3 mb-3" style={{ background: 'rgba(245,158,11,0.05)', border: '1px solid rgba(245,158,11,0.15)' }}>
          <div className="text-[10px]" style={{ color: 'var(--accent-amber)' }}>Waiting for: </div>
          <div className="text-[10px] mt-0.5" style={{ color: 'var(--text-secondary)' }}>{setup.notes}</div>
        </div>
      )}

      {/* Factors */}
      {((signal.supporting_factors?.length > 0) || (signal.risk_factors?.length > 0)) && (
        <div className="grid grid-cols-2 gap-2 mb-3">
          {signal.supporting_factors?.length > 0 && (
            <div>
              <div className="label mb-1" style={{ color: 'rgba(16,185,129,0.5)' }}>Supporting</div>
              {signal.supporting_factors.slice(0, 3).map((f, i) => (
                <div key={i} className="text-[10px] mb-0.5" style={{ color: 'var(--text-secondary)' }}>
                  <span className="text-emerald-500">+</span> {f}
                </div>
              ))}
            </div>
          )}
          {signal.risk_factors?.length > 0 && (
            <div>
              <div className="label mb-1" style={{ color: 'rgba(239,68,68,0.5)' }}>Risks</div>
              {signal.risk_factors.slice(0, 3).map((f, i) => (
                <div key={i} className="text-[10px] mb-0.5" style={{ color: 'var(--text-secondary)' }}>
                  <span className="text-red-500">!</span> {f}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Footer */}
      <div className="flex items-center justify-between pt-2" style={{ borderTop: '1px solid var(--border-dim)' }}>
        <span className="text-[10px] mono" style={{ color: 'var(--text-muted)' }}>
          {signal.ideas_count - signal.invalidated_count} active ideas
        </span>
        {signal.market_price && (
          <span className="text-[10px] mono" style={{ color: 'var(--text-muted)' }}>${signal.market_price.toLocaleString()}</span>
        )}
      </div>
    </div>
  );
}

export function TradeSignals({ symbol = 'BTCUSD' }: { symbol?: string }) {
  const { data, isLoading } = useQuery<SignalsData>({
    queryKey: ['signals', symbol],
    queryFn: () => api.get('/recommendations/signals', { params: { symbol } }).then((r) => r.data),
    refetchInterval: 60_000,
  });

  return (
    <div>
      <div className="label mb-3">Trade Signals</div>
      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="card p-5 h-64 animate-pulse" style={{ background: 'var(--bg-card)' }} />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <SignalCard label="Short-term" sub="< 4H · Scalp / Day trade" signal={data?.short ?? null} />
          <SignalCard label="Medium-term" sub="1D–3D · Swing trade" signal={data?.medium ?? null} />
          <SignalCard label="Long-term" sub="1W+ · Position trade" signal={data?.long ?? null} />
        </div>
      )}
    </div>
  );
}
