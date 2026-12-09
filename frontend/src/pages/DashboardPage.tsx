import { useEffect, useState } from 'react'
import { Card, Col, Row, Statistic, Table, Tag, Timeline } from 'antd'
import { api } from '../api/client'

export function DashboardPage() {
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    try {
      const res = await api.get('/dashboard')
      setData(res.data)
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { void load() }, [])

  const stats = [
    { label: '节点总数', value: data?.nodes?.total ?? 0, suffix: `启用 ${data?.nodes?.active ?? 0}` },
    { label: '订阅源', value: data?.sources?.total ?? 0, suffix: `异常 ${data?.sources?.error ?? 0}` },
    { label: '3X-UI 面板', value: data?.panels?.total ?? 0, suffix: `客户端 ${data?.panels?.clients ?? 0}` },
    { label: '用户', value: data?.users?.total ?? 0, suffix: '注册用户' },
    { label: '订单', value: data?.orders?.total ?? 0, suffix: `实收 ¥${((data?.orders?.revenue_minor ?? 0) / 100).toFixed(2)}` },
    { label: '后台任务', value: data?.pending_jobs ?? 0, suffix: '排队/运行中' },
  ]

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">总览</h1>
          <div className="page-sub">节点、订阅源、面板与业务运营的实时概览</div>
        </div>
        <Tag color={loading ? 'processing' : 'success'}>{loading ? '加载中' : '数据已同步'}</Tag>
      </div>
      <Row gutter={[16, 16]}>
        {stats.map((s) => (
          <Col xs={24} sm={12} xl={8} key={s.label}>
            <Card className="stat-card" loading={loading}>
              <Statistic title={s.label} value={s.value} />
              <div className="stat-label" style={{ marginTop: 6 }}>{s.suffix}</div>
            </Card>
          </Col>
        ))}
      </Row>
      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={14}>
          <Card title="最近刷新记录" className="stat-card">
            <Table
              size="small"
              rowKey="id"
              pagination={false}
              dataSource={data?.recent_runs ?? []}
              columns={[
                { title: '状态', dataIndex: 'status', render: (v) => <Tag color={v === 'succeeded' ? 'success' : v === 'partial' ? 'warning' : 'error'}>{v}</Tag> },
                { title: '解析', dataIndex: 'parsed' },
                { title: '失败', dataIndex: 'failed' },
                { title: '时间', dataIndex: 'created_at', render: (v) => v ? new Date(v).toLocaleString() : '-' },
              ]}
            />
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="最近审计" className="stat-card">
            <Timeline
              items={(data?.recent_audit ?? []).map((a: any) => ({
                children: (
                  <div>
                    <div style={{ fontWeight: 600 }}>{a.action}</div>
                    <div style={{ color: '#8c8c8c', fontSize: 12 }}>{a.actor_email || 'system'} · {a.created_at ? new Date(a.created_at).toLocaleString() : ''}</div>
                  </div>
                ),
              }))}
            />
          </Card>
        </Col>
      </Row>
    </div>
  )
}
