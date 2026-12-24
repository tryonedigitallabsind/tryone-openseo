import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Empty } from './ui'

const axis = { stroke: 'var(--muted)', fontSize: 11, tickLine: false }
const tooltip = { contentStyle: { background: 'var(--surface)', border: '1px solid var(--line)', fontSize: 12 }, cursor: { fill: 'var(--line)' } }

export function Bars({ data, label }: { data: { name: string; value: number; fill?: string }[]; label: string }) {
  if (!data.some((d) => d.value)) return <Empty>No data yet.</Empty>
  return (
    <div role="img" aria-label={`${label}: ${data.map((d) => `${d.name} ${d.value}`).join(', ')}`}>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={data.map((d) => ({ fill: '#83d161', ...d }))}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="name" {...axis} interval={0} />
          <YAxis allowDecimals={false} width={36} {...axis} />
          <Tooltip {...tooltip} />
          <Bar dataKey="value" name={label} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function ScoreHistory({ data }: { data: { name: string; score: number }[] }) {
  if (!data.length) return <Empty>Finish a crawl to see the score history.</Empty>
  return (
    <div role="img" aria-label={`Score history: ${data.map((d) => `${d.name} ${d.score}`).join(', ')}`}>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={data}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="name" {...axis} />
          <YAxis domain={[0, 100]} width={36} {...axis} />
          <Tooltip {...tooltip} />
          <Line dataKey="score" stroke="#83d161" strokeWidth={2} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export const severityBars = (counts: Record<string, number> | undefined) => [
  { name: 'Critical', value: counts?.critical ?? 0, fill: '#ef4444' },
  { name: 'Warning', value: counts?.warning ?? 0, fill: '#d97706' },
  { name: 'Recommend', value: counts?.recommendation ?? 0, fill: '#0ea5e9' },
  { name: 'Info', value: counts?.info ?? 0, fill: '#8a8a8a' },
]
