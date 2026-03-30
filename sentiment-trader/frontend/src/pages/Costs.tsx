import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from 'recharts';
import { systemApi } from '../api/client';
import { Link } from 'react-router-dom';

interface CostEntry {
  timestamp: string;
  idea_id: number | null;
  model: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_usd: number;
  analysis_type: string;
}

interface ModelBreakdown {
  model: string;
  calls: number;
  cost: number;
  input_tokens: number;
  output_tokens: number;
}

interface TypeBreakdown {
  type: string;
  calls: number;
  cost: number;
}

interface CostsData {
  total_cost_usd: number;
  total_calls: number;
  total_input_tokens: number;
  total_output_tokens: number;
  avg_cost_per_call: number;
  model_breakdown: ModelBreakdown[];
  type_breakdown: TypeBreakdown[];
  entries: CostEntry[];
}

function groupByDay(entries: CostEntry[]): { date: string; cost: number; calls: number }[] {
  const map = new Map<string, { cost: number; calls: number }>();
  for (const e of entries) {
    const date = new Date(e.timestamp).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
    const existing = map.get(date) ?? { cost: 0, calls: 0 };
    existing.cost += e.cost_usd;
    existing.calls += 1;
    map.set(date, existing);
  }
  return Array.from(map.entries()).map(([date, v]) => ({
    date, cost: Math.round(v.cost * 10000) / 10000, calls: v.calls,
  }));
}

function formatTokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`;
  return String(n);
}

function shortModel(model: string): string {
  return model.replace('claude-', '').replace('-20250514', '');
}

function typeLabel(t: string): { label: string; cls: string } {
  if (t.startsWith('recommendation')) return { label: 'Rec: ' + t.replace('recommendation_', ''), cls: 'bg-orange-500/20 text-orange-300' };
  if (t === 'combined') return { label: 'Chart+Text', cls: 'bg-purple-500/20 text-purple-300' };
  if (t === 'text_only') return { label: 'Text', cls: 'bg-blue-500/20 text-blue-300' };
  return { label: t, cls: 'bg-gray-500/20 text-gray-300' };
}

// Colorblind-safe palettes
const MODEL_COLORS = ['#06b6d4', '#f59e0b', '#ef4444', '#22c55e', '#ec4899', '#8b5cf6'];
const TYPE_COLORS = ['#22c55e', '#3b82f6', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4'];
const PAGE_SIZE = 20;

export function Costs() {
  const [chartMode, setChartMode] = useState<'cost' | 'calls'>('cost');
  const [page, setPage] = useState(0);
  const { data, isLoading } = useQuery<CostsData>({
    queryKey: ['costs'],
    queryFn: () => systemApi.costs(),
    refetchInterval: 30_000,
  });

  if (isLoading) {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-bold">AI Costs</h1>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="bg-gray-800 rounded-xl p-5 animate-pulse h-24" />
          ))}
        </div>
      </div>
    );
  }

  if (!data || data.total_calls === 0) {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-bold">AI Costs</h1>
        <div className="bg-gray-800 rounded-xl p-8 text-center">
          <p className="text-gray-500">No AI analysis calls yet.</p>
        </div>
      </div>
    );
  }

  const totalCost = data.total_cost_usd ?? 0;
  const totalCalls = data.total_calls ?? 0;
  const avgCost = data.avg_cost_per_call ?? (totalCalls > 0 ? totalCost / totalCalls : 0);
  const totalInput = data.total_input_tokens ?? 0;
  const totalOutput = data.total_output_tokens ?? 0;
  const dailyData = groupByDay(data.entries ?? []);
  const modelData = (data.model_breakdown ?? []).map((m) => ({
    ...m,
    name: shortModel(m.model),
    cost: Math.round(m.cost * 10000) / 10000,
  }));

  const typeData = (data.type_breakdown ?? []).map((t) => ({
    ...t,
    name: t.type === 'combined' ? 'Idea Analysis' : t.type === 'text_only' ? 'Text Analysis' : t.type === 'recommendation' ? 'Recommendations' : t.type === 'knowledge_consolidation' ? 'Consolidation' : t.type,
    cost: Math.round(t.cost * 10000) / 10000,
  }));

  // Pagination
  const allEntries = [...(data.entries ?? [])].reverse();
  const totalPages = Math.ceil(allEntries.length / PAGE_SIZE);
  const pageEntries = allEntries.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">AI Costs</h1>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-gray-800 rounded-xl p-5">
          <div className="text-xs text-gray-500 uppercase tracking-wider mb-1">Total Spend</div>
          <div className="text-2xl font-bold text-white">${totalCost.toFixed(2)}</div>
        </div>
        <div className="bg-gray-800 rounded-xl p-5">
          <div className="text-xs text-gray-500 uppercase tracking-wider mb-1">API Calls</div>
          <div className="text-2xl font-bold text-white">{totalCalls}</div>
        </div>
        <div className="bg-gray-800 rounded-xl p-5">
          <div className="text-xs text-gray-500 uppercase tracking-wider mb-1">Avg Cost / Call</div>
          <div className="text-2xl font-bold text-white">${avgCost.toFixed(4)}</div>
        </div>
        <div className="bg-gray-800 rounded-xl p-5">
          <div className="text-xs text-gray-500 uppercase tracking-wider mb-1">Total Tokens</div>
          <div className="text-2xl font-bold text-white">{formatTokens(totalInput + totalOutput)}</div>
          <div className="text-xs text-gray-500 mt-1">
            {formatTokens(totalInput)} in / {formatTokens(totalOutput)} out
          </div>
        </div>
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Daily Chart */}
        {dailyData.length > 0 && (
          <div className="bg-gray-800 rounded-xl p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-gray-300">Daily Breakdown</h2>
              <div className="flex bg-gray-700 rounded overflow-hidden">
                <button onClick={() => setChartMode('cost')}
                  className={`px-3 py-1 text-xs font-medium ${chartMode === 'cost' ? 'bg-gray-500 text-white' : 'text-gray-400'}`}>
                  Spend
                </button>
                <button onClick={() => setChartMode('calls')}
                  className={`px-3 py-1 text-xs font-medium ${chartMode === 'calls' ? 'bg-gray-500 text-white' : 'text-gray-400'}`}>
                  Calls
                </button>
              </div>
            </div>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={dailyData}>
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#6b7280' }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: '#6b7280' }} axisLine={false} tickLine={false}
                  tickFormatter={(v) => chartMode === 'cost' ? `$${v}` : String(v)} width={50} />
                <Tooltip contentStyle={{ backgroundColor: '#1f2937', border: '1px solid #374151', borderRadius: '8px', fontSize: '12px' }}
                  formatter={(value: number) => chartMode === 'cost' ? [`$${value.toFixed(4)}`, 'Spend'] : [value, 'Calls']} />
                <Bar dataKey={chartMode === 'cost' ? 'cost' : 'calls'}
                  fill={chartMode === 'cost' ? '#8b5cf6' : '#3b82f6'} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}

        {/* Model Breakdown Chart */}
        {modelData.length > 0 && (
          <div className="bg-gray-800 rounded-xl p-6">
            <h2 className="text-lg font-semibold text-gray-300 mb-4">Cost by Model</h2>
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie data={modelData} dataKey="cost" nameKey="name" cx="50%" cy="50%"
                  innerRadius={50} outerRadius={80} paddingAngle={2}>
                  {modelData.map((_entry, i) => (
                    <Cell key={i} fill={MODEL_COLORS[i % MODEL_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ backgroundColor: '#1f2937', border: '1px solid #374151', borderRadius: '8px', fontSize: '12px' }}
                  formatter={(value: number) => [`$${value.toFixed(4)}`, 'Cost']} />
              </PieChart>
            </ResponsiveContainer>
            <div className="mt-3 space-y-1.5">
              {modelData.map((m, i) => (
                <div key={i} className="flex items-center text-xs">
                  <div className="flex items-center gap-2 flex-1 min-w-0">
                    <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: MODEL_COLORS[i % MODEL_COLORS.length] }} />
                    <span className="text-gray-400 font-mono truncate">{m.name}</span>
                  </div>
                  <span className="text-gray-500 w-20 text-right shrink-0">{m.calls} calls</span>
                  <span className="text-white font-mono w-20 text-right shrink-0">${m.cost.toFixed(2)}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Cost by Type */}
        {typeData.length > 0 && (
          <div className="bg-gray-800 rounded-xl p-6">
            <h2 className="text-lg font-semibold text-gray-300 mb-4">Cost by Type</h2>
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie data={typeData} dataKey="cost" nameKey="name" cx="50%" cy="50%"
                  innerRadius={50} outerRadius={80} paddingAngle={2}>
                  {typeData.map((_entry, i) => (
                    <Cell key={i} fill={TYPE_COLORS[i % TYPE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ backgroundColor: '#1f2937', border: '1px solid #374151', borderRadius: '8px', fontSize: '12px' }}
                  formatter={(value: number) => [`$${value.toFixed(4)}`, 'Cost']} />
              </PieChart>
            </ResponsiveContainer>
            <div className="mt-3 space-y-1.5">
              {typeData.map((t, i) => (
                <div key={i} className="flex items-center text-xs">
                  <div className="flex items-center gap-2 flex-1 min-w-0">
                    <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: TYPE_COLORS[i % TYPE_COLORS.length] }} />
                    <span className="text-gray-400 truncate">{t.name}</span>
                  </div>
                  <span className="text-gray-500 w-20 text-right shrink-0">{t.calls} calls</span>
                  <span className="text-white font-mono w-20 text-right shrink-0">${t.cost.toFixed(2)}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Recent Calls Table */}
      <div className="bg-gray-800 rounded-xl p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-gray-300">Recent Calls</h2>
          <span className="text-xs text-gray-500">{allEntries.length} total</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-xs text-gray-500 uppercase tracking-wider border-b border-gray-700">
                <th className="text-left py-2 pr-4">Time</th>
                <th className="text-left py-2 pr-4">Idea</th>
                <th className="text-left py-2 pr-4">Model</th>
                <th className="text-left py-2 pr-4">Type</th>
                <th className="text-right py-2 pr-4">Input</th>
                <th className="text-right py-2 pr-4">Output</th>
                <th className="text-right py-2">Cost</th>
              </tr>
            </thead>
            <tbody>
              {pageEntries.map((e, i) => {
                const tl = typeLabel(e.analysis_type);
                return (
                  <tr key={i} className="border-b border-gray-700/50 hover:bg-gray-700/30">
                    <td className="py-2 pr-4 text-gray-400">
                      {new Date(e.timestamp).toLocaleString(undefined, {
                        month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
                      })}
                    </td>
                    <td className="py-2 pr-4">
                      {e.idea_id ? (
                        <Link to={`/ideas/${e.idea_id}`} className="text-blue-400 hover:underline">#{e.idea_id}</Link>
                      ) : (
                        <span className="text-gray-500">—</span>
                      )}
                    </td>
                    <td className="py-2 pr-4 text-gray-400 text-xs font-mono">{e.model ?? '—'}</td>
                    <td className="py-2 pr-4">
                      <span className={`px-1.5 py-0.5 rounded text-xs font-medium ${tl.cls}`}>{tl.label}</span>
                    </td>
                    <td className="py-2 pr-4 text-right text-gray-400 font-mono">{formatTokens(e.input_tokens)}</td>
                    <td className="py-2 pr-4 text-right text-gray-400 font-mono">{formatTokens(e.output_tokens)}</td>
                    <td className="py-2 text-right text-white font-mono">${e.cost_usd.toFixed(4)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-center gap-2 mt-4">
            <button onClick={() => setPage((p) => Math.max(0, p - 1))} disabled={page === 0}
              className="px-3 py-1.5 bg-gray-700 border border-gray-600 rounded-lg text-sm disabled:opacity-40">
              Previous
            </button>
            <div className="flex gap-1">
              {Array.from({ length: totalPages }, (_, i) => (
                <button key={i} onClick={() => setPage(i)}
                  className={`w-8 h-8 rounded-lg text-sm font-medium ${
                    page === i ? 'bg-blue-600 text-white' : 'bg-gray-700 border border-gray-600 text-gray-400 hover:text-white'
                  }`}>
                  {i + 1}
                </button>
              )).slice(Math.max(0, page - 3), Math.min(totalPages, page + 4))}
            </div>
            <button onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))} disabled={page >= totalPages - 1}
              className="px-3 py-1.5 bg-gray-700 border border-gray-600 rounded-lg text-sm disabled:opacity-40">
              Next
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
