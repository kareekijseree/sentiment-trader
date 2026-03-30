import type { Recommendation } from '../types';

interface Props {
  recommendation: Recommendation | null | undefined;
  isLoading: boolean;
}

export function RecommendationCard({ recommendation, isLoading }: Props) {
  if (isLoading) {
    return (
      <div className="bg-gray-800 rounded-xl p-6 animate-pulse">
        <div className="h-6 bg-gray-700 rounded w-1/3 mb-4" />
        <div className="h-16 bg-gray-700 rounded" />
      </div>
    );
  }

  if (!recommendation) {
    return (
      <div className="bg-gray-800 rounded-xl p-6">
        <h3 className="text-lg font-semibold text-gray-300 mb-2">Latest Recommendation</h3>
        <p className="text-gray-500">No recommendation generated yet.</p>
      </div>
    );
  }

  const actionColors = {
    LONG: 'bg-green-600 text-green-100',
    SHORT: 'bg-red-600 text-red-100',
    HOLD: 'bg-yellow-600 text-yellow-100',
  };

  return (
    <div className="bg-gray-800 rounded-xl p-6">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold text-gray-300">Latest Recommendation</h3>
        <span className={`px-4 py-1.5 rounded-lg font-bold text-lg ${actionColors[recommendation.action]}`}>
          {recommendation.action}
        </span>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm mb-3">
        <div>
          <div className="text-gray-500">Confidence</div>
          <div className="text-white font-medium">{(recommendation.confidence * 100).toFixed(1)}%</div>
        </div>
        <div>
          <div className="text-gray-500">Composite</div>
          <div className="text-white font-medium">{recommendation.composite_score.toFixed(4)}</div>
        </div>
        <div>
          <div className="text-gray-500">Price</div>
          <div className="text-white font-medium">
            {recommendation.market_price ? `$${recommendation.market_price.toLocaleString()}` : 'N/A'}
          </div>
        </div>
        <div>
          <div className="text-gray-500">Ideas Analyzed</div>
          <div className="text-white font-medium">{recommendation.ideas_analyzed}</div>
        </div>
      </div>
      <div className="grid grid-cols-3 gap-3 text-sm mb-3">
        <div>
          <div className="text-gray-500">Chart Signal</div>
          <div className="text-white">{recommendation.chart_signal.toFixed(4)}</div>
        </div>
        <div>
          <div className="text-gray-500">Text Signal</div>
          <div className="text-white">{recommendation.text_signal.toFixed(4)}</div>
        </div>
        <div>
          <div className="text-gray-500">Market Signal</div>
          <div className="text-white">{recommendation.market_signal.toFixed(4)}</div>
        </div>
      </div>
      <p className="text-gray-400 text-xs mt-2">{recommendation.reasoning}</p>
      <p className="text-gray-600 text-xs mt-1">{new Date(recommendation.created_at).toLocaleString()}</p>
    </div>
  );
}
