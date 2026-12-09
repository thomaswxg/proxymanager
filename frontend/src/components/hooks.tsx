import { useEffect, useState } from 'react'
import { Card, Descriptions, message } from 'antd'
import { api, errorMessage } from '../api/client'

export function usePageData<T>(url: string, params?: Record<string, unknown>) {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const reload = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.get(url, { params })
      setData(res.data)
    } catch (err) {
      setError(errorMessage(err))
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void reload() }, [url, JSON.stringify(params)])
  return { data, loading, error, reload }
}

export async function pollJob(jobId: string, onDone: (job: any) => void, timeoutMs = 60000) {
  const start = Date.now()
  const tick = async () => {
    try {
      const { data } = await api.get(`/jobs/${jobId}`)
      if (data.status === 'succeeded' || data.status === 'failed') {
        onDone(data)
        return
      }
    } catch {
      // keep polling
    }
    if (Date.now() - start > timeoutMs) {
      message.warning('任务仍在后台运行，可稍后刷新查看')
      return
    }
    setTimeout(() => void tick(), 1200)
  }
  void tick()
}

export function InfoCard({ title, children }: { title: string; children: React.ReactNode }) {
  return <Card title={title} className="stat-card">{children}</Card>
}

export { Descriptions }
