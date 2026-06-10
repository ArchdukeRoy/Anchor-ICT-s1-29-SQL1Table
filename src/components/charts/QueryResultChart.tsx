import Plot from 'react-plotly.js'

export interface QueryResultChartProps {
  chartType: string
  xColumn: string
  yColumns: string[]
  title: string
  data: Record<string, unknown>[]
}

const PALETTE = ['#4c6ef5', '#f03e3e', '#37b24d', '#f59f00', '#ae3ec9', '#1c7ed6', '#e8590c', '#0ca678']

function asRecords(data: unknown): Record<string, unknown>[] {
  return Array.isArray(data)
    ? data.filter(
        (row): row is Record<string, unknown> =>
          Boolean(row) && typeof row === 'object' && !Array.isArray(row),
      )
    : []
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '-'
  return String(value)
}

function shortLabel(value: unknown, maxLength = 34): string {
  const label = formatValue(value)
  return label.length > maxLength ? `${label.slice(0, maxLength - 1)}…` : label
}

function EmptyState() {
  return (
    <div className="flex h-56 items-center justify-center rounded-lg bg-gray-50 text-sm text-gray-400">
      No data returned for this query.
    </div>
  )
}

function ResultTable({ rows }: { rows: Record<string, unknown>[] }) {
  if (rows.length === 0) return <EmptyState />
  const columns = Object.keys(rows[0])
  return (
    <div className="max-h-72 overflow-auto rounded-lg border border-gray-200">
      <table className="min-w-full divide-y divide-gray-200 text-left text-xs">
        <thead className="sticky top-0 bg-gray-50 text-gray-500">
          <tr>
            {columns.map((col) => (
              <th key={col} className="px-3 py-2 font-semibold">{col}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100 bg-white text-gray-700">
          {rows.map((row, i) => (
            <tr key={i}>
              {columns.map((col) => (
                <td key={col} className="max-w-[220px] truncate px-3 py-2">
                  {formatValue(row[col])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function LineChart({
  rows,
  xColumn,
  yColumns,
}: {
  rows: Record<string, unknown>[]
  xColumn: string
  yColumns: string[]
}) {
  if (rows.length === 0) return <EmptyState />
  const showMarkers = rows.length <= 26
  const xValues = rows.map((row) => formatValue(row[xColumn]))

  return (
    <div className="h-[360px]">
      <Plot
        data={yColumns.map((yCol, i) => ({
          x: xValues,
          y: rows.map((row) => Number(row[yCol] ?? 0)),
          type: 'scatter' as const,
          mode: (showMarkers ? 'lines+markers' : 'lines') as 'lines+markers' | 'lines',
          name: yCol,
          line: { color: PALETTE[i % PALETTE.length], width: 2.5 },
          marker: { color: PALETTE[i % PALETTE.length], size: 5 },
          // Area fill is only applied for single-series lines; overlapping
          // fills on multi-series charts make the data harder to read.
          ...(yColumns.length === 1
            ? { fill: 'tozeroy' as const, fillcolor: 'rgba(76, 110, 245, 0.08)' }
            : {}),
          hovertemplate: `%{x}<br>${yCol}: %{y}<extra></extra>`,
        }))}
        layout={{
          autosize: true,
          margin: { t: 12, r: 24, b: 56, l: 72 },
          paper_bgcolor: 'transparent',
          plot_bgcolor: 'transparent',
          font: { family: 'Inter, system-ui, sans-serif', size: 12, color: '#6b7280' },
          xaxis: {
            automargin: true,
            nticks: 7,
            showgrid: false,
            tickfont: { size: 11, color: '#9ca3af' },
            zeroline: false,
          },
          yaxis: {
            automargin: true,
            showgrid: true,
            gridcolor: 'rgba(243, 244, 246, 0.9)',
            zeroline: false,
            tickfont: { size: 11, color: '#9ca3af' },
          },
          showlegend: yColumns.length > 1,
          legend: { orientation: 'h', y: -0.2 },
          hovermode: 'x unified',
        }}
        config={{ responsive: true, displayModeBar: false, scrollZoom: true }}
        useResizeHandler
        style={{ width: '100%', height: '100%' }}
      />
    </div>
  )
}

function BarChart({
  rows,
  xColumn,
  yColumn,
}: {
  rows: Record<string, unknown>[]
  xColumn: string
  yColumn: string
}) {
  if (rows.length === 0) return <EmptyState />

  // Plotly renders horizontal bars bottom-to-top, so sorting ascending here
  // makes the highest-value bar appear at the top of the chart visually.
  const sorted = [...rows].sort((a, b) => Number(a[yColumn] ?? 0) - Number(b[yColumn] ?? 0))
  const fullLabels = sorted.map((row) => formatValue(row[xColumn]))
  // Scale height by bar count so labels don't overlap on large result sets.
  const height = Math.max(360, sorted.length * 28)

  return (
    <div style={{ height }}>
      <Plot
        data={[
          {
            x: sorted.map((row) => Number(row[yColumn] ?? 0)),
            y: fullLabels.map((l) => shortLabel(l)),
            type: 'bar',
            orientation: 'h',
            marker: { color: PALETTE[0] },
            text: sorted.map((row) => formatValue(row[yColumn])),
            textposition: 'outside',
            customdata: fullLabels,
            hovertemplate: '<b>%{customdata}</b><br>%{x}<extra></extra>',
          },
        ]}
        layout={{
          autosize: true,
          margin: { t: 12, r: 72, b: 48, l: 220 },
          paper_bgcolor: 'transparent',
          plot_bgcolor: 'transparent',
          font: { family: 'Inter, system-ui, sans-serif', size: 12, color: '#6b7280' },
          xaxis: {
            showgrid: true,
            gridcolor: 'rgba(243, 244, 246, 0.9)',
            zeroline: false,
            tickfont: { size: 11, color: '#9ca3af' },
          },
          yaxis: {
            automargin: true,
            showgrid: false,
            tickfont: { size: 11, color: '#6b7280' },
            zeroline: false,
          },
          showlegend: false,
        }}
        config={{ responsive: true, displayModeBar: false }}
        useResizeHandler
        style={{ width: '100%', height: '100%' }}
      />
    </div>
  )
}

function GroupedBarChart({
  rows,
  xColumn,
  yColumns,
}: {
  rows: Record<string, unknown>[]
  xColumn: string
  yColumns: string[]
}) {
  if (rows.length === 0) return <EmptyState />
  const xValues = rows.map((row) => formatValue(row[xColumn]))

  return (
    <div className="h-[360px]">
      <Plot
        data={yColumns.map((yCol, i) => ({
          x: xValues,
          y: rows.map((row) => Number(row[yCol] ?? 0)),
          name: yCol,
          type: 'bar' as const,
          marker: { color: PALETTE[i % PALETTE.length] },
          hovertemplate: `%{x}<br>${yCol}: %{y}<extra></extra>`,
        }))}
        layout={{
          autosize: true,
          barmode: 'group' as const,
          margin: { t: 12, r: 24, b: 80, l: 56 },
          paper_bgcolor: 'transparent',
          plot_bgcolor: 'transparent',
          font: { family: 'Inter, system-ui, sans-serif', size: 12, color: '#6b7280' },
          xaxis: {
            automargin: true,
            showgrid: false,
            tickfont: { size: 11, color: '#9ca3af' },
            zeroline: false,
          },
          yaxis: {
            automargin: true,
            showgrid: true,
            gridcolor: 'rgba(243, 244, 246, 0.9)',
            zeroline: false,
            tickfont: { size: 11, color: '#9ca3af' },
          },
          showlegend: true,
          legend: { orientation: 'h', y: -0.25 },
        }}
        config={{ responsive: true, displayModeBar: false }}
        useResizeHandler
        style={{ width: '100%', height: '100%' }}
      />
    </div>
  )
}

function StackedAreaChart({
  rows,
  xColumn,
  yColumns,
}: {
  rows: Record<string, unknown>[]
  xColumn: string
  yColumns: string[]
}) {
  if (rows.length === 0) return <EmptyState />
  const xValues = rows.map((row) => formatValue(row[xColumn]))

  return (
    <div className="h-[360px]">
      <Plot
        data={yColumns.map((yCol, i) => ({
          x: xValues,
          y: rows.map((row) => Number(row[yCol] ?? 0)),
          name: yCol,
          type: 'scatter' as const,
          mode: 'lines' as const,
          // stackgroup: 'one' tells Plotly to sum traces vertically into stacked areas.
          stackgroup: 'one',
          line: { color: PALETTE[i % PALETTE.length], width: 1.5 },
          hovertemplate: `%{x}<br>${yCol}: %{y}<extra></extra>`,
        }))}
        layout={{
          autosize: true,
          margin: { t: 12, r: 24, b: 56, l: 72 },
          paper_bgcolor: 'transparent',
          plot_bgcolor: 'transparent',
          font: { family: 'Inter, system-ui, sans-serif', size: 12, color: '#6b7280' },
          xaxis: {
            automargin: true,
            nticks: 7,
            showgrid: false,
            tickfont: { size: 11, color: '#9ca3af' },
            zeroline: false,
          },
          yaxis: {
            automargin: true,
            showgrid: true,
            gridcolor: 'rgba(243, 244, 246, 0.9)',
            zeroline: false,
            tickfont: { size: 11, color: '#9ca3af' },
          },
          showlegend: true,
          legend: { orientation: 'h', y: -0.2 },
          hovermode: 'x unified',
        }}
        config={{ responsive: true, displayModeBar: false, scrollZoom: true }}
        useResizeHandler
        style={{ width: '100%', height: '100%' }}
      />
    </div>
  )
}

function ScatterChart({
  rows,
  xColumn,
  yColumn,
}: {
  rows: Record<string, unknown>[]
  xColumn: string
  yColumn: string
}) {
  if (rows.length === 0) return <EmptyState />

  return (
    <div className="h-[360px]">
      <Plot
        data={[
          {
            x: rows.map((row) => Number(row[xColumn] ?? 0)),
            y: rows.map((row) => Number(row[yColumn] ?? 0)),
            type: 'scatter',
            mode: 'markers',
            marker: { color: PALETTE[0], size: 6, opacity: 0.7 },
            hovertemplate: `${xColumn}: %{x}<br>${yColumn}: %{y}<extra></extra>`,
          },
        ]}
        layout={{
          autosize: true,
          margin: { t: 12, r: 24, b: 56, l: 72 },
          paper_bgcolor: 'transparent',
          plot_bgcolor: 'transparent',
          font: { family: 'Inter, system-ui, sans-serif', size: 12, color: '#6b7280' },
          xaxis: {
            automargin: true,
            showgrid: true,
            gridcolor: 'rgba(243, 244, 246, 0.9)',
            zeroline: false,
            tickfont: { size: 11, color: '#9ca3af' },
            title: { text: xColumn, font: { size: 11, color: '#9ca3af' } },
          },
          yaxis: {
            automargin: true,
            showgrid: true,
            gridcolor: 'rgba(243, 244, 246, 0.9)',
            zeroline: false,
            tickfont: { size: 11, color: '#9ca3af' },
            title: { text: yColumn, font: { size: 11, color: '#9ca3af' } },
          },
          showlegend: false,
        }}
        config={{ responsive: true, displayModeBar: false }}
        useResizeHandler
        style={{ width: '100%', height: '100%' }}
      />
    </div>
  )
}

// Dispatches to the correct Plotly chart component based on the chart_type
// returned by the LLM. The chart_type and column names come directly from the
// LLM spec; the data rows come from executing the generated SQL.
export default function QueryResultChart({
  chartType,
  xColumn,
  yColumns,
  title,
  data,
}: QueryResultChartProps) {
  const rows = asRecords(data)
  const yColumn = yColumns[0] ?? ''

  let content
  if (chartType === 'line' || chartType === 'multi-line') {
    content = <LineChart rows={rows} xColumn={xColumn} yColumns={yColumns} />
  } else if (chartType === 'bar') {
    content = <BarChart rows={rows} xColumn={xColumn} yColumn={yColumn} />
  } else if (chartType === 'grouped-bar') {
    content = <GroupedBarChart rows={rows} xColumn={xColumn} yColumns={yColumns} />
  } else if (chartType === 'stacked-area') {
    content = <StackedAreaChart rows={rows} xColumn={xColumn} yColumns={yColumns} />
  } else if (chartType === 'scatter') {
    content = <ScatterChart rows={rows} xColumn={xColumn} yColumn={yColumn} />
  } else {
    content = <ResultTable rows={rows} />
  }

  return (
    <div className="mt-4 rounded-xl border border-gray-200 bg-gray-50/70 p-6">
      <div className="mb-4">
        <h3 className="text-base font-semibold text-gray-900">{title}</h3>
      </div>
      {content}
    </div>
  )
}
