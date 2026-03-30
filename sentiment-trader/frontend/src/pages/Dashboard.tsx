import { SentimentGauge } from '../components/SentimentGauge';
import { FearGreedGauge } from '../components/FearGreedGauge';
import { PriceDisplay } from '../components/PriceDisplay';
import { PriceChart } from '../components/PriceChart';
import { SentimentChart } from '../components/SentimentChart';
import { TradeSignals } from '../components/TradeSignals';
import { IdeaCarousel } from '../components/IdeaCarousel';
import { useSymbol } from '../contexts/SymbolContext';
import {
  useAggregatedSentiment,
  useMarketData,
} from '../api/hooks';

export function Dashboard() {
  const { symbol } = useSymbol();
  const { data: sentiment, isLoading: sentimentLoading } = useAggregatedSentiment(symbol);
  const { data: market, isLoading: marketLoading } = useMarketData(symbol);

  return (
    <div className="space-y-5 fade-in">
      {/* Top metrics */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <PriceDisplay market={market} isLoading={marketLoading} />
        <SentimentGauge sentiment={sentiment} isLoading={sentimentLoading} />
        <FearGreedGauge />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <PriceChart symbol={symbol} />
        <SentimentChart symbol={symbol} />
      </div>

      {/* Trade signals */}
      <TradeSignals symbol={symbol} />

      {/* Recent ideas carousel */}
      <IdeaCarousel symbol={symbol} />
    </div>
  );
}
