import { Link } from 'react-router-dom';
import type { Idea } from '../types';

function timeAgo(dateStr: string): string {
  const now = Date.now();
  const then = new Date(dateStr).getTime();
  const seconds = Math.floor((now - then) / 1000);
  if (seconds < 60) return 'now';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days}d ago`;
  return `${Math.floor(days / 30)}mo ago`;
}

const sentColors: Record<string, { color: string; bg: string; glow: string; arrow: string }> = {
  bullish: { color: 'var(--accent-green)', bg: 'rgba(16,185,129,0.08)', glow: 'glow-green', arrow: '▲' },
  bearish: { color: 'var(--accent-red)', bg: 'rgba(239,68,68,0.08)', glow: 'glow-red', arrow: '▼' },
  neutral: { color: 'var(--accent-amber)', bg: 'rgba(245,158,11,0.08)', glow: 'glow-amber', arrow: '●' },
};

interface Props {
  idea: Idea;
}

export function IdeaCard({ idea }: Props) {
  const sc = idea.ai_sentiment ? sentColors[idea.ai_sentiment] : null;

  return (
    <Link
      to={`/ideas/${idea.id}`}
      className={`block card p-4 transition-all hover:scale-[1.01] ${sc?.glow ?? ''}`}
      style={{ background: 'var(--bg-card)' }}
    >
      {/* Top: title + sentiment */}
      <div className="flex items-start justify-between gap-2 mb-2">
        <h4 className="text-sm font-semibold leading-tight line-clamp-2 flex-1" style={{ color: 'var(--text-primary)' }}>
          {idea.title}
        </h4>
        {sc ? (
          <span
            className="shrink-0 px-2 py-0.5 rounded mono text-[10px] font-bold"
            style={{ color: sc.color, background: sc.bg }}
          >
            {sc.arrow} {idea.ai_sentiment!.toUpperCase()}
            {idea.ai_confidence != null && ` ${(idea.ai_confidence * 100).toFixed(0)}%`}
          </span>
        ) : (
          <span className="shrink-0 px-2 py-0.5 rounded text-[10px]" style={{ color: 'var(--text-muted)', background: 'var(--bg-surface)' }}>
            Pending
          </span>
        )}
      </div>

      <p className="text-[11px] line-clamp-2 mb-2" style={{ color: 'var(--text-secondary)' }}>{idea.description}</p>

      {/* Meta */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3 text-[10px]" style={{ color: 'var(--text-muted)' }}>
          <span>{idea.author}</span>
          <span>{idea.likes} likes</span>
          <span>{idea.comments_count} comments</span>
        </div>
        <div className="flex items-center gap-2">
          {idea.ai_sentiment_score != null && (
            <span className="mono text-[10px] font-bold" style={{ color: sc?.color ?? 'var(--text-muted)' }}>
              {idea.ai_sentiment_score > 0 ? '+' : ''}{idea.ai_sentiment_score.toFixed(2)}
            </span>
          )}
          <span className="text-[10px]" style={{ color: 'var(--text-muted)' }}>{timeAgo(idea.timestamp)}</span>
        </div>
      </div>
    </Link>
  );
}
