import { useRef } from 'react';
import { Link } from 'react-router-dom';
import { useIdeas } from '../api/hooks';
import type { Idea } from '../types';

function timeAgo(dateStr: string): string {
  const seconds = Math.floor((Date.now() - new Date(dateStr).getTime()) / 1000);
  if (seconds < 60) return 'now';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h`;
  return `${Math.floor(hours / 24)}d`;
}

const sentColors: Record<string, string> = {
  bullish: 'var(--accent-green)',
  bearish: 'var(--accent-red)',
  neutral: 'var(--accent-amber)',
};

function MiniCard({ idea }: { idea: Idea }) {
  const color = idea.ai_sentiment ? sentColors[idea.ai_sentiment] ?? 'var(--text-muted)' : undefined;

  return (
    <Link
      to={`/ideas/${idea.id}`}
      className="shrink-0 w-56 card p-3 transition-all hover:scale-[1.02]"
      style={{ background: 'var(--bg-card)' }}
    >
      <div className="flex items-start justify-between gap-1.5 mb-1.5">
        <h4 className="text-[11px] font-medium leading-tight line-clamp-2 flex-1" style={{ color: 'var(--text-primary)' }}>
          {idea.title}
        </h4>
        {idea.ai_sentiment && (
          <span className="shrink-0 mono text-[10px] font-bold" style={{ color }}>
            {idea.ai_sentiment === 'bullish' ? '▲' : idea.ai_sentiment === 'bearish' ? '▼' : '●'}
          </span>
        )}
      </div>
      <div className="flex items-center justify-between">
        <span className="text-[10px]" style={{ color: 'var(--text-muted)' }}>{idea.author}</span>
        <span className="mono text-[10px]" style={{ color: 'var(--text-muted)' }}>{timeAgo(idea.timestamp)}</span>
      </div>
      {idea.ai_sentiment_score != null && (
        <div className="mt-1.5 h-0.5 rounded-full" style={{ background: 'var(--bg-surface)' }}>
          <div
            className="h-0.5 rounded-full"
            style={{
              width: `${((idea.ai_sentiment_score + 1) / 2) * 100}%`,
              background: color,
            }}
          />
        </div>
      )}
    </Link>
  );
}

export function IdeaCarousel({ symbol = 'BTCUSD' }: { symbol?: string }) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const { data, isLoading } = useIdeas({ symbol, limit: 10 });
  const ideas = data?.items ?? [];

  const scroll = (dir: 'left' | 'right') => {
    if (!scrollRef.current) return;
    scrollRef.current.scrollBy({ left: dir === 'left' ? -240 : 240, behavior: 'smooth' });
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-3">
        <div className="label">Recent Ideas</div>
        <div className="flex items-center gap-2">
          <Link to="/ideas" className="text-[10px] font-medium" style={{ color: 'var(--accent-indigo)' }}>View all →</Link>
          <button onClick={() => scroll('left')}
            className="w-6 h-6 rounded card flex items-center justify-center text-xs transition-colors"
            style={{ color: 'var(--text-muted)' }}>‹</button>
          <button onClick={() => scroll('right')}
            className="w-6 h-6 rounded card flex items-center justify-center text-xs transition-colors"
            style={{ color: 'var(--text-muted)' }}>›</button>
        </div>
      </div>
      {isLoading ? (
        <div className="flex gap-3 overflow-hidden">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="shrink-0 w-56 h-20 card animate-pulse" style={{ background: 'var(--bg-card)' }} />
          ))}
        </div>
      ) : (
        <div ref={scrollRef} className="flex gap-3 overflow-x-auto scrollbar-hide pb-1">
          {ideas.map((idea) => <MiniCard key={idea.id} idea={idea} />)}
        </div>
      )}
    </div>
  );
}
