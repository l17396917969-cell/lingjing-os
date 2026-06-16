import React from 'react';
import {
  BarChart, Bar, PieChart, Pie, Cell, LineChart, Line,
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
} from 'recharts';
import type { ChartBlock } from './types';

interface Props {
  block: ChartBlock;
}

// B 端可视化 6 色调色板（lingjing-ui-core token 对齐）
const CHART_COLORS = [
  'var(--theme-primary, #0066CC)',
  'var(--color-signal-green, #00A383)',
  'var(--color-warning-amber, #D97706)',
  'var(--color-pulse-cyan, #0099AA)',
  'var(--color-info-indigo, #4338CA)',
  'var(--color-error-red, #DC2626)',
];

export const RichChart: React.FC<Props> = ({ block }) => {
  const dataKeys = block.data.length > 0
    ? Object.keys(block.data[0]).filter((k) => k !== 'name')
    : [];

  return (
    <div className="pj-rich-chart">
      <div className="pj-rich-chart-head">
        <span className="pj-rich-chart-title">{block.title}</span>
      </div>
      <div className="pj-rich-chart-body">
        <ResponsiveContainer width="100%" height={220}>
          {block.chartType === 'bar' ? (
            <BarChart data={block.data} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--theme-border-base, rgba(28,102,196,0.12))" />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: 'var(--theme-text-secondary, #64748b)' }} />
              <YAxis tick={{ fontSize: 11, fill: 'var(--theme-text-secondary, #64748b)' }} />
              <Tooltip
                contentStyle={{
                  fontSize: 12,
                  borderRadius: 8,
                  border: '1px solid var(--theme-border-base, rgba(28,102,196,0.15))',
                  background: 'var(--bg-card, #fff)',
                }}
              />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              {dataKeys.map((key, i) => (
                <Bar key={key} dataKey={key} fill={CHART_COLORS[i % CHART_COLORS.length]} radius={[3, 3, 0, 0]} />
              ))}
            </BarChart>
          ) : block.chartType === 'pie' ? (
            <PieChart>
              <Pie
                data={block.data}
                dataKey={dataKeys[0] || 'value'}
                nameKey="name"
                cx="50%"
                cy="50%"
                outerRadius={70}
                label={({ name, percent }) => `${name} ${((percent ?? 0) * 100).toFixed(0)}%`}
                labelLine={{ stroke: 'var(--theme-text-secondary, #94a3b8)', strokeWidth: 1 }}
              >
                {block.data.map((_, i) => (
                  <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{
                  fontSize: 12,
                  borderRadius: 8,
                  border: '1px solid var(--theme-border-base, rgba(28,102,196,0.15))',
                  background: 'var(--bg-card, #fff)',
                }}
              />
            </PieChart>
          ) : (
            <LineChart data={block.data} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--theme-border-base, rgba(28,102,196,0.12))" />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: 'var(--theme-text-secondary, #64748b)' }} />
              <YAxis tick={{ fontSize: 11, fill: 'var(--theme-text-secondary, #64748b)' }} />
              <Tooltip
                contentStyle={{
                  fontSize: 12,
                  borderRadius: 8,
                  border: '1px solid var(--theme-border-base, rgba(28,102,196,0.15))',
                  background: 'var(--bg-card, #fff)',
                }}
              />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              {dataKeys.map((key, i) => (
                <Line key={key} type="monotone" dataKey={key} stroke={CHART_COLORS[i % CHART_COLORS.length]} strokeWidth={2} dot={{ r: 3 }} />
              ))}
            </LineChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
};
