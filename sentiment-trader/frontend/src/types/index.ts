export interface Idea {
  id: number;
  tradingview_id: string;
  symbol: string;
  title: string;
  description: string;
  author: string;
  chart_url: string;
  screenshot_path: string | null;
  idea_url: string;
  likes: number;
  comments_count: number;
  label: string;
  timestamp: string;
  scraped_at: string;
  ai_sentiment: string | null;
  ai_sentiment_score: number | null;
  ai_confidence: number | null;
}

export interface Analysis {
  id: number;
  idea_id: number;
  analysis_type: string;
  sentiment: string;
  sentiment_score: number;
  confidence: number;
  signals_json: string;
  summary: string;
  created_at: string;
}

export interface IdeaWithAnalyses extends Idea {
  analyses: Analysis[];
}

export interface AggregatedSentiment {
  symbol: string;
  overall_sentiment: string;
  overall_score: number;
  average_confidence: number;
  bullish_count: number;
  bearish_count: number;
  neutral_count: number;
  total_analyses: number;
  chart_avg_score: number;
  text_avg_score: number;
}

export interface Recommendation {
  id: number;
  symbol: string;
  action: 'LONG' | 'SHORT' | 'HOLD';
  confidence: number;
  composite_score: number;
  chart_signal: number;
  text_signal: number;
  market_signal: number;
  reasoning: string;
  market_price: number | null;
  ideas_analyzed: number;
  created_at: string;
}

export interface MarketData {
  symbol: string;
  price: number;
  volume_24h: number;
  price_change_24h: number;
  price_change_pct_24h: number;
  high_24h: number;
  low_24h: number;
  source: string;
  recorded_at: string;
}

export interface IdeasPage {
  items: Idea[];
  total: number;
  limit: number;
  offset: number;
}

export interface ScrapeResponse {
  status: string;
  ideas_scraped: number;
  symbol: string;
}

export interface GenerateResponse {
  status: string;
  recommendation: Recommendation;
}
