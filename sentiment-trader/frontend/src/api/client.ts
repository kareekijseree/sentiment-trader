import axios from 'axios';
import type {
  Idea,
  IdeasPage,
  IdeaWithAnalyses,
  AggregatedSentiment,
  Recommendation,
  MarketData,
  ScrapeResponse,
  GenerateResponse,
} from '../types';

const api = axios.create({
  baseURL: '/api/v1',
});

export const ideasApi = {
  list: (params: { symbol?: string; sort?: string; limit?: number; offset?: number } = {}) =>
    api.get<IdeasPage>('/ideas', { params: { limit: 20, ...params } }).then((r) => r.data),
  get: (id: number) =>
    api.get<IdeaWithAnalyses>(`/ideas/${id}`).then((r) => r.data),
  scrape: (symbol = 'BTCUSD', max_ideas = 20) =>
    api.post<ScrapeResponse>('/ideas/scrape', { symbol, max_ideas }).then((r) => r.data),
};

export interface SentimentDay {
  date: string;
  bullish: number;
  bearish: number;
  neutral: number;
}

export interface SentimentHistory {
  symbol: string;
  days: number;
  data: SentimentDay[];
}

export const analysesApi = {
  aggregate: (symbol = 'BTCUSD') =>
    api.get<AggregatedSentiment>('/analyses/aggregate', { params: { symbol } }).then((r) => r.data),
  analyze: (ideaId: number) =>
    api.post(`/analyses/analyze/${ideaId}`).then((r) => r.data),
  sentimentHistory: (symbol = 'BTCUSD', days = 30) =>
    api.get<SentimentHistory>('/analyses/sentiment-history', { params: { symbol, days } }).then((r) => r.data),
};

export const recommendationsApi = {
  latest: (symbol = 'BTCUSD') =>
    api.get<Recommendation | null>('/recommendations/latest', { params: { symbol } }).then((r) => r.data),
  list: (symbol = 'BTCUSD', limit = 20) =>
    api.get<Recommendation[]>('/recommendations', { params: { symbol, limit } }).then((r) => r.data),
  generate: (symbol = 'BTCUSD') =>
    api.post<GenerateResponse>('/recommendations/generate', { symbol }).then((r) => r.data),
};

export interface PricePoint {
  time: number;
  price: number;
}

export interface ChartData {
  symbol: string;
  days: number;
  prices: PricePoint[];
}

export interface Candle {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
}

export interface OhlcData {
  symbol: string;
  days: number;
  candles: Candle[];
}

export const marketApi = {
  get: (symbol = 'BTCUSD') =>
    api.get<MarketData>(`/market/${symbol}`).then((r) => r.data),
  chart: (symbol = 'BTCUSD', days = 7) =>
    api.get<ChartData>(`/market/${symbol}/chart`, { params: { days } }).then((r) => r.data),
  ohlc: (symbol = 'BTCUSD', days = 7) =>
    api.get<OhlcData>(`/market/${symbol}/ohlc`, { params: { days } }).then((r) => r.data),
  fearGreed: (symbol = 'BTCUSD') =>
    api.get('/market/fear-greed/index', { params: { symbol } }).then((r) => r.data),
};

// Agent session management
export interface AgentSessionSummary {
  session_id: string;
  title: string;
  last_modified: string;
  created_at: string;
}

export interface AgentSessionMessages {
  session_id: string;
  messages: Array<Record<string, unknown>>;
}

export const agentApi = {
  listSessions: (limit = 50) =>
    api.get<AgentSessionSummary[]>('/agent/sessions', { params: { limit } }).then((r) => r.data),
  getSessionMessages: (sessionId: string, limit = 200, offset = 0) =>
    api.get<AgentSessionMessages>(`/agent/sessions/${sessionId}`, { params: { limit, offset } }).then((r) => r.data),
  renameSession: (sessionId: string, title: string) =>
    api.put(`/agent/sessions/${sessionId}`, { title }).then((r) => r.data),
  deleteSession: (sessionId: string) =>
    api.delete(`/agent/sessions/${sessionId}`).then((r) => r.data),
};

export const systemApi = {
  health: () => api.get('/system/health').then((r) => r.data),
  costs: () => api.get('/system/costs').then((r) => r.data),
  memory: (symbol?: string) => api.get('/system/memory', { params: { symbol } }).then((r) => r.data),
  symbols: () => api.get('/system/symbols').then((r) => r.data),
  addSymbol: (data: { ticker: string; name: string; type: string; exchange?: string; tradingview_symbol?: string }) =>
    api.post('/system/symbols', data).then((r) => r.data),
  updateSymbol: (ticker: string, data: Record<string, unknown>) =>
    api.put(`/system/symbols/${ticker}`, data).then((r) => r.data),
  deleteSymbol: (ticker: string) =>
    api.delete(`/system/symbols/${ticker}`).then((r) => r.data),
  jobs: () => api.get('/system/jobs').then((r) => r.data),
  getSchedule: () => api.get('/system/schedule').then((r) => r.data),
  updateSchedule: (schedules: Record<string, string>) =>
    api.put('/system/schedule', { schedules }).then((r) => r.data),
  memoryArchive: (date?: string) =>
    api.get('/system/memory/archive', { params: date ? { date } : {} }).then((r) => r.data),
};
