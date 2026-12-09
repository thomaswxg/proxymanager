import { useEffect, useState } from 'react'
import { Button, Card, Space, Table, Tag, message } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api/client'
import type { Order } from '../types'

const statusColor: Record<string, string> = {
  created: 'default', pending_payment: 'warning', paid: 'processing',
  fulfilled: 'success', cancelled: 'default', expired: 'default', failed: 'error', refunded: 'purple',
}

export function OrdersPage() {
  const [rows, setRows] = useState<Order[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const { data } = await api.get('/orders', { params: { page: 1, page_size: 50 } })
      setRows(data.items)
      setTotal(data.total)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { void load() }, [])

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">订单管理</h1>
          <div className="page-sub">状态机、支付交易与对账入口；成功状态只由服务端验签确认</div>
        </div>
        <Space><Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button></Space>
      </div>
      <Card className="stat-card">
        <Table
          rowKey="id" loading={loading} dataSource={rows} pagination={{ total, pageSize: 50 }}
          columns={[
            { title: '订单号', dataIndex: 'order_no', render: (v) => <span className="mono">{v}</span> },
            { title: '金额', render: (_, r) => `¥${(r.amount_minor / 100).toFixed(2)} ${r.currency}` },
            { title: '状态', dataIndex: 'status', render: (v) => <Tag color={statusColor[v] || 'default'}>{v}</Tag> },
            { title: '渠道', dataIndex: 'provider', render: (v) => v || '-' },
            { title: '交易号', dataIndex: 'provider_trade_no', render: (v) => v ? <span className="mono">{v}</span> : '-' },
            { title: '创建时间', dataIndex: 'created_at', render: (v) => v ? new Date(v).toLocaleString() : '-' },
          ]}
        />
      </Card>
    </div>
  )
}
