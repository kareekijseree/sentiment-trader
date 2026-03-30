import { useParams, Link } from 'react-router-dom';
import { useIdea, useAnalyzeIdea } from '../api/hooks';
import type { Analysis } from '../types';

function parseSignals(analysis: Analysis) {
  try {
    return JSON.parse(analysis.signals_json);
  } catch {
    return {};
  }
}

function fmt(n: number | string): string {
  return Number(n).toLocaleString();
}

function SentimentBadge({ sentiment, confidence }: { sentiment: string; confidence: number }) {
  const config = {
    bullish: { bg: 'bg-green-500/20', border: 'border-green-500/40', text: 'text-green-400' },
    bearish: { bg: 'bg-red-500/20', border: 'border-red-500/40', text: 'text-red-400' },
    neutral: { bg: 'bg-yellow-500/20', border: 'border-yellow-500/40', text: 'text-yellow-400' },
  }[sentiment] ?? { bg: 'bg-gray-500/20', border: 'border-gray-500/40', text: 'text-gray-400' };

  return (
    <div className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl border ${config.bg} ${config.border}`}>
      <span className={`text-lg font-bold ${config.text}`}>{sentiment.toUpperCase()}</span>
      <span className="text-gray-400 text-sm">{(confidence * 100).toFixed(0)}% confidence</span>
    </div>
  );
}

function AnalysisCard({ analysis }: { analysis: Analysis }) {
  const signals = parseSignals(analysis);
  const levels = signals.key_levels ?? {};
  const trend = signals.trend ?? {};
  const patterns = (signals.patterns ?? []) as string[];
  const conditions = (signals.conditions ?? []) as string[];
  const keyPoints = (signals.key_points ?? []) as string[];

  const support = (levels.support_zones ?? []) as (string | number)[];
  const resistance = (levels.resistance_zones ?? []) as (string | number)[];
  const entry = levels.entry_price as number | null;
  const targets = (levels.take_profit_targets ?? []) as (string | number)[];
  const stop = levels.stop_loss as number | null;

  const hasLevels = support.length > 0 || resistance.length > 0 || entry || targets.length > 0 || stop;

  const trendColor =
    trend.direction === 'uptrend' ? 'text-green-400' :
    trend.direction === 'downtrend' ? 'text-red-400' :
    trend.direction === 'reversal' ? 'text-yellow-400' :
    'text-gray-400';

  return (
    <div className="space-y-4">
      {/* Header: Sentiment + Type */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="px-2 py-0.5 rounded text-xs font-medium bg-blue-500/20 text-blue-400 border border-blue-500/30">
            Claude AI
          </span>
          <span className="text-xs text-gray-500">
            {analysis.analysis_type === 'combined' ? 'Chart + Text' : 'Text Only'}
          </span>
        </div>
        <SentimentBadge sentiment={analysis.sentiment} confidence={analysis.confidence} />
      </div>

      {/* Summary */}
      <p className="text-gray-300 text-sm leading-relaxed">{analysis.summary}</p>

      {/* Price Levels Grid */}
      {hasLevels && (
        <div className="bg-gray-900/50 rounded-lg p-4 border border-gray-700/50">
          <h5 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">Price Levels</h5>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
            {support.length > 0 && (
              <div>
                <div className="text-xs text-green-500 font-medium mb-1">Support</div>
                {support.map((s, i) => (
                  <div key={i} className="text-white text-sm font-mono">${fmt(s)}</div>
                ))}
              </div>
            )}
            {resistance.length > 0 && (
              <div>
                <div className="text-xs text-red-500 font-medium mb-1">Resistance</div>
                {resistance.map((r, i) => (
                  <div key={i} className="text-white text-sm font-mono">${fmt(r)}</div>
                ))}
              </div>
            )}
            {entry && (
              <div>
                <div className="text-xs text-blue-400 font-medium mb-1">Entry</div>
                <div className="text-white text-sm font-mono">${fmt(entry)}</div>
              </div>
            )}
            {stop && (
              <div>
                <div className="text-xs text-red-400 font-medium mb-1">Stop Loss</div>
                <div className="text-white text-sm font-mono">${fmt(stop)}</div>
              </div>
            )}
            {targets.length > 0 && (
              <div className="col-span-2 md:col-span-3">
                <div className="text-xs text-emerald-400 font-medium mb-1">Take Profit Targets</div>
                <div className="flex items-center gap-1.5 flex-wrap">
                  {targets.map((t, i) => (
                    <span key={i} className="flex items-center gap-1.5">
                      <span className="text-white text-sm font-mono bg-emerald-500/10 px-2 py-0.5 rounded">${fmt(t)}</span>
                      {i < targets.length - 1 && <span className="text-gray-600">→</span>}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Trend + Patterns row */}
      {(trend.direction || patterns.length > 0) && (
        <div className="flex flex-wrap gap-4">
          {trend.direction && (
            <div className="bg-gray-900/50 rounded-lg px-4 py-3 border border-gray-700/50 flex-1 min-w-[200px]">
              <h5 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Trend</h5>
              <div className="flex items-center gap-2">
                <span className={`font-semibold ${trendColor}`}>{trend.direction}</span>
                {trend.timeframe && <span className="text-gray-500 text-sm">({trend.timeframe})</span>}
                {trend.strength && (
                  <span className="text-xs px-1.5 py-0.5 rounded bg-gray-700 text-gray-300">{trend.strength}</span>
                )}
              </div>
            </div>
          )}
          {patterns.length > 0 && (
            <div className="bg-gray-900/50 rounded-lg px-4 py-3 border border-gray-700/50 flex-1 min-w-[200px]">
              <h5 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Patterns</h5>
              <div className="flex flex-wrap gap-1.5">
                {patterns.map((p, i) => (
                  <span key={i} className="px-2.5 py-1 rounded-full bg-purple-500/15 text-purple-300 text-xs font-medium border border-purple-500/20">
                    {p}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Conditions */}
      {conditions.length > 0 && (
        <div className="bg-gray-900/50 rounded-lg p-4 border border-gray-700/50">
          <h5 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Conditions & Triggers</h5>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-1.5">
            {conditions.map((c, i) => (
              <div key={i} className="flex items-start gap-2 text-sm">
                <span className="text-amber-500 mt-1 shrink-0 text-xs">▸</span>
                <span className="text-amber-200/80">{c}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Key Points */}
      {keyPoints.length > 0 && (
        <div className="bg-gray-900/50 rounded-lg p-4 border border-gray-700/50">
          <h5 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Key Points</h5>
          <ul className="space-y-1.5">
            {keyPoints.map((p: string, i: number) => (
              <li key={i} className="text-sm text-gray-300 flex items-start gap-2">
                <span className="text-gray-600 mt-0.5 shrink-0">•</span>
                {p}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Footer: Meta */}
      <div className="flex items-center justify-between pt-2 border-t border-gray-700/50">
        <div className="flex gap-4 text-xs text-gray-500">
          {signals.author_conviction && (
            <>
              <span>Conviction: <span className="text-gray-300 font-medium">{signals.author_conviction}</span></span>
              <span>Reasoning: <span className="text-gray-300 font-medium">{signals.reasoning_quality}</span></span>
              <span>Community: <span className="text-gray-300 font-medium">{signals.community_agreement}</span></span>
            </>
          )}
        </div>
        <span className="text-xs text-gray-600">
          Score: {analysis.sentiment_score.toFixed(2)} | {new Date(analysis.created_at).toLocaleString()}
        </span>
      </div>
    </div>
  );
}

export function IdeaDetail() {
  const { id } = useParams<{ id: string }>();
  const ideaId = Number(id) || 0;
  const { data: idea, isLoading } = useIdea(ideaId);
  const analyze = useAnalyzeIdea();

  if (isLoading) {
    return <div className="animate-pulse bg-gray-800 rounded-xl p-6 h-64" />;
  }

  if (!idea) {
    return (
      <div className="text-gray-500">
        Idea not found. <Link to="/ideas" className="text-blue-400 hover:underline">Back to ideas</Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Link to="/ideas" className="text-blue-400 hover:underline text-sm">Back to Ideas</Link>

      {/* Title + Meta */}
      <div className="bg-gray-800 rounded-xl p-6">
        <h1 className="text-xl font-bold mb-2">{idea.title}</h1>
        <div className="flex items-center gap-3 text-sm text-gray-400">
          <span>by <span className="text-gray-300">{idea.author}</span></span>
          <span className="text-gray-600">|</span>
          <span>{idea.likes} likes</span>
          <span className="text-gray-600">|</span>
          <span>{idea.comments_count} comments</span>
          <span className="text-gray-600">|</span>
          <span>{new Date(idea.timestamp).toLocaleString()}</span>
        </div>
      </div>

      {/* Chart Image */}
      {idea.screenshot_path && (
        <img
          src={`/screenshots/${idea.screenshot_path.split(/[/\\]/).pop()}`}
          alt="Chart"
          className="rounded-xl border border-gray-700 w-full"
        />
      )}

      {/* AI Analysis — moved to top */}
      <div className="bg-gray-800 rounded-xl p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold">AI Analysis</h2>
          <button
            onClick={() => analyze.mutate(ideaId)}
            disabled={analyze.isPending}
            className="px-4 py-2 bg-purple-600 hover:bg-purple-700 disabled:bg-purple-800 disabled:cursor-not-allowed rounded-lg text-sm font-medium transition-colors"
          >
            {analyze.isPending ? 'Analyzing...' : idea.analyses.length > 0 ? 'Re-analyze' : 'Analyze with AI'}
          </button>
        </div>
        {analyze.isError && (
          <div className="bg-red-900/50 border border-red-700 rounded-lg p-3 text-red-300 text-sm mb-4">
            Analysis failed. Check your API key.
          </div>
        )}
        {idea.analyses.length > 0 ? (
          <div className="space-y-6">
            {idea.analyses.map((analysis) => (
              <AnalysisCard key={analysis.id} analysis={analysis} />
            ))}
          </div>
        ) : (
          <div className="text-center py-8">
            <p className="text-gray-500 text-sm">No analysis yet</p>
            <p className="text-gray-600 text-xs mt-1">Click "Analyze with AI" to run Claude analysis on this idea</p>
          </div>
        )}
      </div>

      {/* Description */}
      <div className="bg-gray-800 rounded-xl p-6">
        <h2 className="text-lg font-semibold mb-3">Description</h2>
        <p className="text-gray-300 whitespace-pre-wrap text-sm leading-relaxed">{idea.description}</p>
        {idea.idea_url && (
          <a
            href={idea.idea_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-block mt-4 text-blue-400 hover:underline text-sm"
          >
            View on TradingView
          </a>
        )}
      </div>

      {/* Comments */}
      {idea.comments_json && (() => {
        try {
          const comments = JSON.parse(idea.comments_json) as { author: string; text: string }[];
          if (comments.length === 0) return null;
          return (
            <div className="bg-gray-800 rounded-xl p-6">
              <h2 className="text-lg font-semibold mb-3">Comments ({comments.length})</h2>
              <div className="space-y-3">
                {comments.map((c, i) => (
                  <div key={i} className="flex gap-3">
                    <div className="w-8 h-8 rounded-full bg-gray-700 flex items-center justify-center shrink-0 text-xs text-gray-400 font-medium">
                      {c.author[0]?.toUpperCase() ?? '?'}
                    </div>
                    <div>
                      <span className="text-blue-400 text-sm font-medium">{c.author}</span>
                      <p className="text-gray-300 text-sm mt-0.5">{c.text}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          );
        } catch { return null; }
      })()}
    </div>
  );
}
