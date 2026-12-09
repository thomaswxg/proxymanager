import { useEffect, useState } from 'react'
import { Button, Card, Col, Empty, Form, Input, Modal, Row, Select, Space, Statistic, Table, Tag, message } from 'antd'
import { CopyOutlined, PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api/client'
import { useAuth } from '../stores/auth'
import type { Order, Plan } from '../types'

export function PortalHome() {
  const { user } = useAuth()
  const [data, setData] = useState<any>(null)
  const [plans, setPlans] = useState<Plan[]>([])
  const [orderOpen, setOrderOpen] = useState(false)
  const [selectedPlan, setSelectedPlan] = useState<string>()
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    try {
      const [overview, planRes] = await Promise.all([api.get('/portal/overview'), api.get('/plans', { params: { page: 1, page_size: 20 } })])
      setData(overview.data)
      setPlans(planRes.data.items)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { void load() }, [])

  const createOrder = async () => {
    if (!selectedPlan) return
    try {
      await api.post('/portal/orders', { plan_id: selectedPlan })
      message.success('订单已创建（模拟支付）')
      setOrderOpen(false)
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const sub = data?.subscription
  const used = sub ? ((sub.used_bytes || 0) / 1024 / 1024 / 1024).toFixed(2) : '0'
  const quota = sub?.quota_bytes ? (sub.quota_bytes / 1024 / 1024 / 1024).toFixed(1) + ' GB' : '不限'

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">你好，{user?.display_name || user?.email}</h1>
          <div className="page-sub">查看套餐、流量、到期时间和订阅连接</div>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setOrderOpen(true)}>购买套餐</Button>
        </Space>
      </div>
      {!sub ? (
        <Card className="stat-card"><Empty description="当前没有有效套餐，请先购买或联系管理员" /></Card>
      ) : (
        <Row gutter={[16, 16]}>
          <Col xs={24} sm={12} xl={6}><Card className="stat-card" loading={loading}><Statistic title="套餐状态" value={sub.status} /></Card></Col>
          <Col xs={24} sm={12} xl={6}><Card className="stat-card" loading={loading}><Statistic title="已用流量" value={used} suffix="GB" /></Card><div className="stat-label">套餐额度 {quota}</div></Col>
          <Col xs={24} sm={12} xl={6}><Card className="stat-card" loading={loading}><Statistic title="到期时间" value={sub.expires_at ? new Date(sub.expires_at).toLocaleDateString() : '-'} /></Card></Col>
          <Col xs={24} sm={12} xl={6}><Card className="stat-card" loading={loading}><Statistic title="可用节点" value={data.node_count} /></Card></Col>
        </Row>
      )}
      <Card className="stat-card" title="套餐目录" style={{ marginTop: 16 }}>
        <Table
          rowKey="id" dataSource={plans} pagination={false}
          columns={[
            { title: '套餐', dataIndex: 'name', render: (v, r) => <div><div style={{ fontWeight: 600 }}>{v}</div><div style={{ color: '#8c8c8c', fontSize: 12 }}>{r.description}</div></div> },
            { title: '价格', dataIndex: 'amount_minor', render: (v, r) => `¥${(v / 100).toFixed(2)} ${r.currency}` },
            { title: '期限', dataIndex: 'duration_days', render: (v) => `${v} 天` },
            { title: '流量', dataIndex: 'traffic_limit_bytes', render: (v) => v ? `${(v / 1024 / 1024 / 1024).toFixed(1)} GB` : '不限' },
          ]}
        />
      </Card>
      <Modal title="创建订单（模拟支付）" open={orderOpen} onCancel={() => setOrderOpen(false)} onOk={() => void createOrder()}>
        <Select style={{ width: '100%' }} placeholder="选择套餐" value={selectedPlan} onChange={setSelectedPlan} options={plans.map((p) => ({ value: p.id, label: `${p.name} · ¥${(p.amount_minor / 100).toFixed(2)}` }))} />
      </Modal>
    </div>
  )
}

export function PortalSubscription() {
  const [data, setData] = useState<any>(null)
  const [tokens, setTokens] = useState<any[]>([])
  const [token, setToken] = useState('')
  const [fmt, setFmt] = useState('clash')
  const [preview, setPreview] = useState('')

  const load = async () => {
    try {
      const [subRes, tokenRes] = await Promise.all([api.get('/portal/subscription'), api.get('/portal/tokens')])
      setData(subRes.data)
      setTokens(tokenRes.data)
    } catch (err) {
      message.error(errorMessage(err))
    }
  }
  useEffect(() => { void load() }, [])

  const createToken = async () => {
    try {
      const { data } = await api.post('/portal/tokens')
      setToken(data.token)
      message.success('令牌已生成，请立即复制')
      void load()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const previewConfig = async () => {
    if (!token) { message.warning('请先生成订阅令牌'); return }
    try {
      const res = await api.get(`/sub/${token}`, { params: { fmt } })
      setPreview(typeof res.data === 'string' ? res.data : JSON.stringify(res.data, null, 2))
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">我的订阅</h1>
          <div className="page-sub">订阅令牌只存哈希，可随时吊销；不同格式按客户端能力生成</div>
        </div>
        <Space>
          <Button onClick={() => void createToken()} type="primary">生成订阅令牌</Button>
        </Space>
      </div>
      {token && (
        <Card className="stat-card" style={{ marginBottom: 16 }} title="新令牌（仅显示一次）">
          <Space.Compact style={{ width: '100%' }}>
            <Input value={token} readOnly />
            <Button icon={<CopyOutlined />} onClick={() => { void navigator.clipboard.writeText(token); message.success('已复制') }}>复制</Button>
          </Space.Compact>
          <div style={{ marginTop: 8 }}>订阅地址：<span className="mono">{location.origin}/api/v1/sub/{token}</span></div>
        </Card>
      )}
      <Row gutter={16}>
        <Col xs={24} lg={12}>
          <Card className="stat-card" title="已授权节点">
            <Table
              rowKey="id" size="small" dataSource={data?.nodes ?? []} pagination={false}
              columns={[
                { title: '节点', dataIndex: 'name' },
                { title: '协议', dataIndex: 'protocol', render: (v) => <Tag>{v}</Tag> },
                { title: '延迟', dataIndex: 'latency_ms', render: (v) => v != null ? `${v} ms` : '-' },
              ]}
            />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card className="stat-card" title="订阅令牌">
            <Table
              rowKey="id" size="small" dataSource={tokens} pagination={false}
              columns={[
                { title: '前缀', dataIndex: 'prefix' },
                { title: '状态', dataIndex: 'status', render: (v) => <Tag color={v === 'active' ? 'success' : 'default'}>{v}</Tag> },
                { title: '最后使用', dataIndex: 'last_used_at', render: (v) => v ? new Date(v).toLocaleString() : '-' },
              ]}
            />
          </Card>
        </Col>
      </Row>
      <Card className="stat-card" title="配置预览" style={{ marginTop: 16 }} extra={
        <Space>
          <Select style={{ width: 160 }} value={fmt} onChange={setFmt} options={[{ value: 'clash', label: 'Clash' }, { value: 'base64', label: 'Base64' }, { value: 'singbox', label: 'sing-box' }]} />
          <Button onClick={() => void previewConfig()}>预览</Button>
        </Space>
      }>
        {preview ? <pre className="code-preview">{preview}</pre> : <Empty description="生成令牌后可预览实际订阅输出" />}
      </Card>
    </div>
  )
}

export function PortalOrders() {
  const [rows, setRows] = useState<Order[]>([])
  useEffect(() => {
    void (async () => {
      try {
        const { data } = await api.get('/portal/orders')
        setRows(data)
      } catch (err) {
        message.error(errorMessage(err))
      }
    })()
  }, [])
  return (
    <div>
      <div className="page-header"><div><h1 className="page-title">我的账单</h1><div className="page-sub">订单与支付状态</div></div></div>
      <Card className="stat-card">
        <Table rowKey="id" dataSource={rows} pagination={false} columns={[
          { title: '订单号', dataIndex: 'order_no', render: (v) => <span className="mono">{v}</span> },
          { title: '金额', render: (_, r) => `¥${(r.amount_minor / 100).toFixed(2)}` },
          { title: '状态', dataIndex: 'status', render: (v) => <Tag color={v === 'fulfilled' ? 'success' : 'warning'}>{v}</Tag> },
          { title: '创建时间', dataIndex: 'created_at', render: (v) => v ? new Date(v).toLocaleString() : '-' },
        ]} />
      </Card>
    </div>
  )
}

