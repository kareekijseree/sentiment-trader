import { useState, useMemo } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import { useSentimentHistory } from '../api/hooks';

const RANGES = [
  { label: '7D', days: 7 },
  { label: '14D', days: 14 },
  { label: '30D', days: 30 },
];

function formatDate(date: string): string {
  const d = new Date(date + 'T00:00:00');
  return d.toLocaleDateString([], { month: 'short', day: 'numeric' });
}

interface Props {
  symbol?: string;
}

export function SentimentChart({ symbol }: Props) {
  const [days, setDays] = useState(14);
  const { data, isLoading } = useSentimentHistory(symbol, days);

  const chartData = useMemo(() => {
    if (!data?.data) return [];
    return data.data.map((d) => {
      const total = d.bullish + d.bearish + d.neutral;
      if (total === 0) return { date: d.date, bullish: 0, neutral: 0, bearish: 0, total: 0 };
      return {
        date: d.date,
        bullish: Math.round((d.bullish / total) * 100),
        neutral: Math.round((d.neutral / total) * 100),
        bearish: Math.round((d.bearish / total) * 100),
        total,
        rawBullish: d.bullish,
        rawNeutral: d.neutral,
        rawBearish: d.bearish,
      };
    });
  }, [data]);

  return (
    <div className="bg-[#1a1a2e] rounded-lg p-4 border border-gray-800">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-medium text-gray-400">Daily Sentiment</h3>
        <div className="flex gap-1">
          {RANGES.map((r) => (
            <button
              key={r.days}
              onClick={() => setDays(r.days)}
              className={`px-2 py-0.5 text-xs rounded transition-colors ${
                days === r.days
                  ? 'bg-indigo-600 text-white'
                  : 'text-gray-500 hover:text-gray-300'
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>

      {isLoading || !data ? (
        <div className="h-[200px] flex items-center justify-center text-gray-600 text-sm">
          Loading...
        </div>
      ) : chartData.length === 0 ? (
        <div className="h-[200px] flex items-center justify-center text-gray-600 text-sm">
          No sentiment data
        </div>
      ) : (
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={chartData} barCategoryGap="20%">
            <XAxis
              dataKey="date"
              tickFormatter={formatDate}
              tick={{ fill: '#6b7280', fontSize: 11 }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              tick={{ fill: '#6b7280', fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              domain={[0, 100]}
              tickFormatter={(v) => `${v}%`}
            />
            <Tooltip
              contentStyle={{
                background: '#111827',
                border: '1px solid #374151',
                borderRadius: '8px',
                fontSize: 12,
              }}
              labelFormatter={(label) => formatDate(label as string)}
              formatter={(value: number, name: string, props: any) => {
                const raw = props.payload[`raw${name.charAt(0).toUpperCase() + name.slice(1)}`];
                return [`${value}% (${raw})`, name.charAt(0).toUpperCase() + name.slice(1)];
              }}
            />
            <Legend
              iconType="circle"
              iconSize={8}
              wrapperStyle={{ fontSize: 11, paddingTop: 4 }}
            />
            <Bar dataKey="bullish" stackId="a" fill="#22c55e" name="Bullish" radius={[0, 0, 0, 0]} />
            <Bar dataKey="neutral" stackId="a" fill="#eab308" name="Neutral" />
            <Bar dataKey="bearish" stackId="a" fill="#ef4444" name="Bearish" radius={[2, 2, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}
