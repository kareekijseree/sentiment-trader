import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { ideasApi, analysesApi, recommendationsApi, marketApi, agentApi } from './client';

export function useIdeas(params: { symbol?: string; sort?: string; limit?: number; offset?: number } = {}) {
  return useQuery({
    queryKey: ['ideas', params],
    queryFn: () => ideasApi.list(params),
  });
}

export function useIdea(id: number) {
  return useQuery({
    queryKey: ['idea', id],
    queryFn: () => ideasApi.get(id),
    enabled: id > 0,
  });
}

export function useScrape() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ symbol, max_ideas }: { symbol?: string; max_ideas?: number } = {}) =>
      ideasApi.scrape(symbol, max_ideas),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['ideas'] }),
  });
}

export function useAnalyzeIdea() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ideaId: number) => analysesApi.analyze(ideaId),
    onSuccess: (_data, ideaId) => {
      qc.invalidateQueries({ queryKey: ['idea', ideaId] });
      qc.invalidateQueries({ queryKey: ['sentiment'] });
    },
  });
}

export function useAggregatedSentiment(symbol?: string) {
  return useQuery({
    queryKey: ['sentiment', symbol],
    queryFn: () => analysesApi.aggregate(symbol),
  });
}

export function useSentimentHistory(symbol?: string, days = 30) {
  return useQuery({
    queryKey: ['sentiment', 'history', symbol, days],
    queryFn: () => analysesApi.sentimentHistory(symbol, days),
    refetchInterval: 300_000,
  });
}

export function useLatestRecommendation(symbol?: string) {
  return useQuery({
    queryKey: ['recommendation', 'latest', symbol],
    queryFn: () => recommendationsApi.latest(symbol),
  });
}

export function useRecommendations(symbol?: string) {
  return useQuery({
    queryKey: ['recommendations', symbol],
    queryFn: () => recommendationsApi.list(symbol),
  });
}

export function useGenerateRecommendation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (symbol?: string) => recommendationsApi.generate(symbol),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['recommendation'] });
      qc.invalidateQueries({ queryKey: ['recommendations'] });
      qc.invalidateQueries({ queryKey: ['sentiment'] });
    },
  });
}

export function useMarketData(symbol?: string) {
  return useQuery({
    queryKey: ['market', symbol],
    queryFn: () => marketApi.get(symbol),
    refetchInterval: 60_000,
  });
}

export function usePriceChart(symbol?: string, days = 7) {
  return useQuery({
    queryKey: ['market', 'chart', symbol, days],
    queryFn: () => marketApi.chart(symbol, days),
    refetchInterval: 300_000,
  });
}

export function useFearGreed(symbol?: string) {
  return useQuery({
    queryKey: ['fearGreed', symbol],
    queryFn: () => marketApi.fearGreed(symbol),
    refetchInterval: 300_000,
  });
}

export function useOhlc(symbol?: string, days = 7) {
  return useQuery({
    queryKey: ['market', 'ohlc', symbol, days],
    queryFn: () => marketApi.ohlc(symbol, days),
    refetchInterval: 300_000,
  });
}

// ── Agent session hooks ─────────────────────────────────────────

export function useAgentSessions(limit = 50) {
  return useQuery({
    queryKey: ['agent', 'sessions'],
    queryFn: () => agentApi.listSessions(limit),
    refetchInterval: 30_000,
  });
}

export function useSessionMessages(sessionId: string | null) {
  return useQuery({
    queryKey: ['agent', 'session', sessionId],
    queryFn: () => agentApi.getSessionMessages(sessionId!),
    enabled: !!sessionId,
  });
}

export function useRenameSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, title }: { sessionId: string; title: string }) =>
      agentApi.renameSession(sessionId, title),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['agent', 'sessions'] }),
  });
}

export function useDeleteSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => agentApi.deleteSession(sessionId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['agent', 'sessions'] }),
  });
}
