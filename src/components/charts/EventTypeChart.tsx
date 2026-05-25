import { useEffect, useState } from 'react'
import { API_BASE, DEFAULT_EVENT } from '@/lib/api'

export default function EventTypeChart() {
  const [image, setImage] = useState<string>('')
  const [error, setError] = useState(false)

  useEffect(() => {
    fetch(`${API_BASE}/signals/${DEFAULT_EVENT}/event-type/chart`)
      .then((r) => r.json())
      .then((data: { image: string }) => setImage(data.image))
      .catch(() => setError(true))
  }, [])

  if (error) {
    return (
      <div className="flex h-full items-center justify-center text-sm text-gray-400">
        Could not load chart.
      </div>
    )
  }

  if (!image) {
    return (
      <div className="flex h-full items-center justify-center text-sm text-gray-400">
        Loading…
      </div>
    )
  }

  return (
    <img
      src={`data:image/png;base64,${image}`}
      alt="Events by Type"
      className="h-full w-full object-contain"
    />
  )
}
