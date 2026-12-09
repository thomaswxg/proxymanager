import { useEffect, useState } from 'react'
import { Button, Card, Drawer, Form, Input, Modal, Select, Space, Table, Tag, Tooltip, message } from 'antd'
import { ApiOutlined, PlusOutlined, ReloadOutlined, ThunderboltOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api/client'
import { pollJob } from '../components/hooks'
import type { Group, NodeItem } from '../types'

const protocolColor: Record<string, string> = { vless: 'blue', vmess: 'purple', trojan: 'orange', ss: 'green', hysteria2: 'magenta' }

export function NodesPage() {
  const [rows, setRows] = useState<NodeItem[]>([])
  const [groups, setGroups] = useState<Group[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)
  const [q, setQ] = useState('')
  const [protocol, setProtocol] = useState<string | undefined>()
  const [statusFilter, setStatusFilter] = useState<string | undefined>()
  const [selected, setSelected] = useState<string[]>([])
  const [groupModal, setGroupModal] = useState(false)
  const [groupForm] = Form.useForm()
  const [bulkGroup, setBulkGroup] = useState<string | undefined>()
  const [detail, setDetail] = useState<any>(null)
  const [detailOpen, setDetailOpen] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const [{ data }, groupRes] = await Promise.all([
        api.get('/nodes', { params: { page, page_size: 20, q: q || undefined, protocol, status: statusFilter } }),
        api.get('/node-groups'),
      ])
      setRows(data.items)
      setTotal(data.total)
      setGroups(groupRes.data)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { void load() }, [page, protocol, statusFilter])

  const openDetail = async (record: NodeItem) => {
    try {
      const { data } = await api.get(`/nodes/${record.id}`)
      setDetail(data)
      setDetailOpen(true)
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const probe = async (record: NodeItem) => {
    try {
      const { data } = await api.post(`/nodes/${record.id}/probe`)
      message.info('测速任务已提交')
      pollJob(data.job_id, (job) => {
        if (job.status === 'succeeded') message.success(`TCP ${job.result?.latency_ms ?? '-'} ms / ${job.result?.status}`)
        else message.error(job.error_message || '测速失败')
        void load()
      })
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const createGroup = async () => {
    const values = await groupForm.validateFields()
    try {
      await api.post('/node-groups', values)
      message.success('分组已创建')
      setGroupModal(false)
      groupForm.resetFields()
      void load()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const moveToGroup = async () => {
    if (!bulkGroup || !selected.length) return
    try {
      await api.post('/nodes/bulk-group', { node_ids: selected, group_id: bulkGroup, action: 'add' })
      message.success('已批量加入分组')
      setSelected([])
      void load()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">节点管理</h1>
          <div className="page-sub">统一协议字段、去重、分组与延迟质量</div>
        </div>
        <Space wrap>
          <Select
            allowClear placeholder="协议" style={{ width: 130 }} value={protocol} onChange={setProtocol}
            options={['vless', 'vmess', 'trojan', 'ss', 'hysteria2'].map((p) => ({ value: p, label: p }))}
          />
          <Select
            allowClear placeholder="延迟状态" style={{ width: 140 }} value={statusFilter} onChange={setStatusFilter}
            options={[{ value: 'up', label: '可达' }, { value: 'timeout', label: '超时' }, { value: 'refused', label: '拒绝' }, { value: 'dns_error', label: 'DNS 错误' }]}
          />
          <Input.Search placeholder="搜索名称/服务器" value={q} onChange={(e) => setQ(e.target.value)} onSearch={() => void load()} style={{ width: 220 }} />
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          <Button icon={<PlusOutlined />} onClick={() => setGroupModal(true)}>新建分组</Button>
        </Space>
      </div>
      <Card className="stat-card">
        {selected.length > 0 && (
          <Space style={{ marginBottom: 12 }}>
            <span>已选 {selected.length} 个节点</span>
            <Select placeholder="移动到分组" style={{ width: 180 }} value={bulkGroup} onChange={setBulkGroup} options={groups.map((g) => ({ value: g.id, label: g.name }))} />
            <Button type="primary" onClick={() => void moveToGroup()}>批量加入</Button>
          </Space>
        )}
        <Table
          rowKey="id"
          loading={loading}
          dataSource={rows}
          rowSelection={{ selectedRowKeys: selected, onChange: (keys) => setSelected(keys as string[]) }}
          pagination={{ current: page, total, pageSize: 20, onChange: setPage }}
          columns={[
            { title: '名称', dataIndex: 'name', render: (v, r) => <a onClick={() => void openDetail(r)}><div style={{ fontWeight: 600 }}>{v}</div><div className="mono" style={{ color: '#8c8c8c' }}>{r.server}:{r.port}</div></a> },
            { title: '协议', dataIndex: 'protocol', width: 110, render: (v) => <Tag color={protocolColor[v] || 'default'}>{v.toUpperCase()}</Tag> },
            { title: '传输', dataIndex: 'transport', width: 90, render: (v, r) => <Tag>{v}{r.tls_enabled ? ' · TLS' : ''}</Tag> },
            { title: '标签', dataIndex: 'tags', render: (tags: string[]) => tags?.length ? tags.map((t) => <Tag key={t}>{t}</Tag>) : '-' },
            {
              title: '延迟', width: 120,
              render: (_, r) => r.latency_ms != null
                ? <Tag color={r.latency_ms < 200 ? 'success' : r.latency_ms < 500 ? 'warning' : 'error'}>{r.latency_ms} ms</Tag>
                : <Tag>{r.latency_status || 'unknown'}</Tag>,
            },
            {
              title: '操作', width: 130,
              render: (_, r) => <Button size="small" icon={<ThunderboltOutlined />} onClick={() => void probe(r)}>测速</Button>,
            },
          ]}
        />
      </Card>

      <Modal title="新建分组" open={groupModal} onCancel={() => setGroupModal(false)} onOk={() => void createGroup()}>
        <Form form={groupForm} layout="vertical" initialValues={{ color: '#1677ff' }}>
          <Form.Item name="name" label="名称" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="description" label="描述"><Input /></Form.Item>
        </Form>
      </Modal>

      <Drawer title={detail?.name} open={detailOpen} onClose={() => setDetailOpen(false)} width={560}>
        {detail && (
          <div>
            <Space direction="vertical" size={12} style={{ width: '100%' }}>
              <Card size="small" title="连接信息">
                <div className="mono">{detail.protocol}://{detail.server}:{detail.port}</div>
                <div style={{ marginTop: 8 }}>TLS: <Tag>{String(detail.tls_enabled)}</Tag> SNI: {detail.sni || '-'} 传输: {detail.transport}</div>
              </Card>
              <Card size="small" title="网络参数">
                <pre className="code-preview">{JSON.stringify(detail.network_options, null, 2)}</pre>
              </Card>
              <Card size="small" title="安全参数">
                <pre className="code-preview">{JSON.stringify(detail.security_options, null, 2)}</pre>
              </Card>
              <Card size="small" title="来源分组">
                <div>来源：{detail.source_ids?.length || 0} 个 · 分组：{detail.group_ids?.length || 0} 个</div>
              </Card>
            </Space>
          </div>
        )}
      </Drawer>
    </div>
  )
}
