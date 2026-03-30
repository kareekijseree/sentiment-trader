import { useState } from 'react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  ComposedChart,
  Bar,
} from 'recharts';
import { usePriceChart, useOhlc } from '../api/hooks';
import type { Candle } from '../api/client';

const RANGES = [
  { label: '24H', days: 1 },
  { label: '7D', days: 7 },
  { label: '30D', days: 30 },
  { label: '90D', days: 90 },
];

function formatTime(time: number, days: number): string {
  const d = new Date(time);
  if (days <= 1) return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  if (days <= 7) return d.toLocaleDateString([], { weekday: 'short', hour: '2-digit', minute: '2-digit' });
  return d.toLocaleDateString([], { month: 'short', day: 'numeric' });
}

interface Props {
  symbol?: string;
}

function LineChart({ symbol, days }: { symbol: string; days: number }) {
  const { data, isLoading } = usePriceChart(symbol, days);
  const prices = data?.prices ?? [];
  const isPositive = prices.length >= 2 && prices[prices.length - 1].price >= prices[0].price;
  const color = isPositive ? '#22c55e' : '#ef4444';

  if (isLoading) return <div className="h-52 bg-gray-700 rounded animate-pulse" />;
  if (!prices.length) return <div className="h-52 flex items-center justify-center text-gray-500">No data</div>;

  return (
    <ResponsiveContainer width="100%" height={220}>
      <AreaChart data={prices}>
        <defs>
          <linearGradient id="priceGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.3} />
            <stop offset="100%" stopColor={color} stopOpacity={0} />
          </linearGradient>
        </defs>
        <XAxis
          dataKey="time"
          tickFormatter={(t) => formatTime(t, days)}
          tick={{ fontSize: 11, fill: '#6b7280' }}
          axisLine={false}
          tickLine={false}
          minTickGap={40}
        />
        <YAxis
          domain={['auto', 'auto']}
          tick={{ fontSize: 11, fill: '#6b7280' }}
          axisLine={false}
          tickLine={false}
          tickFormatter={(v) => `$${(v / 1000).toFixed(1)}k`}
          width={55}
        />
        <Tooltip
          contentStyle={{ backgroundColor: '#1f2937', border: '1px solid #374151', borderRadius: '8px', fontSize: '12px' }}
          labelFormatter={(t) => new Date(t).toLocaleString()}
          formatter={(value: number) => [`$${value.toLocaleString()}`, 'Price']}
        />
        <Area type="monotone" dataKey="price" stroke={color} strokeWidth={2} fill="url(#priceGrad)" dot={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

function CandlestickChart({ symbol, days }: { symbol: string; days: number }) {
  const { data, isLoading } = useOhlc(symbol, days);
  const candles = data?.candles ?? [];

  if (isLoading) return <div className="h-52 bg-gray-700 rounded animate-pulse" />;
  if (!candles.length) return <div className="h-52 flex items-center justify-center text-gray-500">No data</div>;

  const allLows = candles.map((c) => c.low);
  const allHighs = candles.map((c) => c.high);
  const minPrice = Math.min(...allLows);
  const maxPrice = Math.max(...allHighs);
  const padding = (maxPrice - minPrice) * 0.05;

  return (
    <ResponsiveContainer width="100%" height={220}>
      <ComposedChart data={candles}>
        <XAxis
          dataKey="time"
          tickFormatter={(t) => formatTime(t, days)}
          tick={{ fontSize: 11, fill: '#6b7280' }}
          axisLine={false}
          tickLine={false}
          minTickGap={40}
        />
        <YAxis
          domain={[minPrice - padding, maxPrice + padding]}
          tick={{ fontSize: 11, fill: '#6b7280' }}
          axisLine={false}
          tickLine={false}
          tickFormatter={(v) => `$${(v / 1000).toFixed(1)}k`}
          width={55}
        />
        <Tooltip
          contentStyle={{ backgroundColor: '#1f2937', border: '1px solid #374151', borderRadius: '8px', fontSize: '12px' }}
          labelFormatter={(t) => new Date(t).toLocaleString()}
          content={({ active, payload, label }) => {
            if (!active || !payload?.[0]) return null;
            const d = payload[0].payload;
            return (
              <div style={{ backgroundColor: '#1f2937', border: '1px solid #374151', borderRadius: '8px', padding: '8px', fontSize: '12px' }}>
                <div style={{ color: '#9ca3af', marginBottom: 4 }}>{new Date(label).toLocaleString()}</div>
                <div style={{ color: '#fff' }}>O: ${d.open.toLocaleString()}</div>
                <div style={{ color: '#fff' }}>H: ${d.high.toLocaleString()}</div>
                <div style={{ color: '#fff' }}>L: ${d.low.toLocaleString()}</div>
                <div style={{ color: d.close >= d.open ? '#22c55e' : '#ef4444' }}>C: ${d.close.toLocaleString()}</div>
              </div>
            );
          }}
        />
        {/* Invisible bars just to make recharts render — actual candles drawn via customized shape */}
        <Bar dataKey="high" fill="transparent" barSize={Math.max(2, Math.min(12, 600 / candles.length))}
          shape={(props: Record<string, unknown>) => {
            const { x, width, payload } = props as { x: number; y: number; width: number; height: number; payload: Candle };
            if (!payload) return <g />;
            // Access the chart's internal scale via the YAxis
            const yScale = (props as Record<string, unknown>)['background'] as unknown;
            // We need to compute Y positions from the domain
            const chartHeight = 220 - 30 - 5; // approx usable height (minus axis)
            const range = (maxPrice + padding) - (minPrice - padding);
            const toY = (v: number) => 5 + chartHeight * (1 - (v - (minPrice - padding)) / range);

            const isGreen = payload.close >= payload.open;
            const color = isGreen ? '#22c55e' : '#ef4444';
            const cx = x + width / 2;
            const bodyTop = toY(Math.max(payload.open, payload.close));
            const bodyBot = toY(Math.min(payload.open, payload.close));
            const wickTop = toY(payload.high);
            const wickBot = toY(payload.low);
            const bodyW = Math.max(2, width * 0.7);

            return (
              <g>
                <line x1={cx} y1={wickTop} x2={cx} y2={wickBot} stroke={color} strokeWidth={1} />
                <rect
                  x={cx - bodyW / 2}
                  y={bodyTop}
                  width={bodyW}
                  height={Math.max(1, bodyBot - bodyTop)}
                  fill={color}
                />
              </g>
            );
          }}
        />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function PriceChart({ symbol = 'BTCUSD' }: Props) {
  const [days, setDays] = useState(7);
  const [chartType, setChartType] = useState<'line' | 'candle'>('line');

  return (
    <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-3">
          <div className="label">{symbol} Price</div>
          <div className="flex rounded overflow-hidden" style={{ border: '1px solid var(--border-dim)' }}>
            <button
              onClick={() => setChartType('line')}
              className={`px-2 py-0.5 text-[10px] font-medium transition-colors ${
                chartType === 'line' ? 'text-indigo-300' : ''
              }`}
              style={{
                background: chartType === 'line' ? 'rgba(99,102,241,0.15)' : 'transparent',
                color: chartType === 'line' ? undefined : 'var(--text-muted)',
              }}
            >
              Line
            </button>
            <button
              onClick={() => setChartType('candle')}
              className={`px-2 py-0.5 text-[10px] font-medium transition-colors ${
                chartType === 'candle' ? 'text-indigo-300' : ''
              }`}
              style={{
                background: chartType === 'candle' ? 'rgba(99,102,241,0.15)' : 'transparent',
                color: chartType === 'candle' ? undefined : 'var(--text-muted)',
              }}
            >
              Candle
            </button>
          </div>
        </div>
        <div className="flex gap-1">
          {RANGES.map((r) => (
            <button
              key={r.days}
              onClick={() => setDays(r.days)}
              className="px-2 py-0.5 rounded text-[10px] font-medium transition-colors"
              style={{
                background: days === r.days ? 'rgba(99,102,241,0.15)' : 'transparent',
                color: days === r.days ? '#a5b4fc' : 'var(--text-muted)',
              }}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>

      {chartType === 'line' ? (
        <LineChart symbol={symbol} days={days} />
      ) : (
        <CandlestickChart symbol={symbol} days={days} />
      )}
    </div>
  );
}
