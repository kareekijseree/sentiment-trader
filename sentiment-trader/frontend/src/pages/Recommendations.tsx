import { useState } from 'react';
import { useRecommendations, useGenerateRecommendation } from '../api/hooks';

export function Recommendations() {
  const [symbol] = useState('BTCUSD');
  const { data: recs, isLoading } = useRecommendations(symbol);
  const generate = useGenerateRecommendation();

  const actionColors = {
    LONG: 'bg-green-900 text-green-300',
    SHORT: 'bg-red-900 text-red-300',
    HOLD: 'bg-yellow-900 text-yellow-300',
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Recommendations</h1>
        <button
          onClick={() => generate.mutate(symbol)}
          disabled={generate.isPending}
          className="px-4 py-2 bg-purple-600 hover:bg-purple-700 disabled:bg-purple-800 rounded-lg text-sm font-medium"
        >
          {generate.isPending ? 'Generating...' : 'Generate New'}
        </button>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="bg-gray-800 rounded-xl p-4 animate-pulse h-24" />
          ))}
        </div>
      ) : recs && recs.length > 0 ? (
        <div className="space-y-3">
          {recs.map((rec) => (
            <div key={rec.id} className="bg-gray-800 rounded-xl p-4">
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-3">
                  <span className={`px-3 py-1 rounded-lg text-sm font-bold ${actionColors[rec.action]}`}>
                    {rec.action}
                  </span>
                  <span className="text-gray-300 font-medium">{rec.symbol}</span>
                  {rec.market_price && (
                    <span className="text-gray-500 text-sm">${rec.market_price.toLocaleString()}</span>
                  )}
                </div>
                <span className="text-gray-500 text-sm">{new Date(rec.created_at).toLocaleString()}</span>
              </div>
              <div className="grid grid-cols-4 gap-4 text-sm mb-2">
                <div>
                  <span className="text-gray-500">Confidence: </span>
                  <span className="text-white">{(rec.confidence * 100).toFixed(1)}%</span>
                </div>
                <div>
                  <span className="text-gray-500">Chart: </span>
                  <span className="text-white">{rec.chart_signal.toFixed(3)}</span>
                </div>
                <div>
                  <span className="text-gray-500">Text: </span>
                  <span className="text-white">{rec.text_signal.toFixed(3)}</span>
                </div>
                <div>
                  <span className="text-gray-500">Market: </span>
                  <span className="text-white">{rec.market_signal.toFixed(3)}</span>
                </div>
              </div>
              <p className="text-gray-400 text-xs">{rec.reasoning}</p>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-gray-500">No recommendations yet.</p>
      )}
    </div>
  );
}
