export interface QueryResultChartProps {
  image: string
  title: string
}

export default function QueryResultChart({ image, title }: QueryResultChartProps) {
  if (!image) {
    return (
      <div className="flex h-56 items-center justify-center rounded-lg bg-gray-50 text-sm text-gray-400">
        No chart available.
      </div>
    )
  }

  return (
    <div className="mt-4 rounded-xl border border-gray-200 bg-gray-50/70 p-6">
      <div className="mb-4">
        <h3 className="text-base font-semibold text-gray-900">{title}</h3>
      </div>
      <img
        src={`data:image/png;base64,${image}`}
        alt={title}
        className="w-full rounded-lg"
      />
    </div>
  )
}
