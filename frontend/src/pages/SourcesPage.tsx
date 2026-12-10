import { useEffect, useState } from 'react'
import { Button, Card, Drawer, Form, Input, InputNumber, Modal, Popconfirm, Select, Space, Switch, Table, Tag, Tooltip, message } from 'antd'
import { DeleteOutlined, HistoryOutlined, PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api/client'
import { pollJob } from '../components/hooks'
import type { RefreshRun, Source } from '../types'

export function SourcesPage() {
  const [rows, setRows] = useState<Source[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)
  const [open, setOpen] = useState(false)
  const [form] = Form.useForm()
  const [runsOpen, setRunsOpen] = useState(false)
  const [runs, setRuns] = useState<RefreshRun[]>([])
  const [activeSource, setActiveSource] = useState<Source | null>(null)

  const load = async () => {
    setLoading(true)
    try {
      const { data } = await api.get('/sources', { params: { page, page_size: 20 } })
      setRows(data.items)
      setTotal(data.total)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { void load() }, [page])

  const submit = async () => {
    const values = await form.validateFields()
    try {
      await api.post('/sources', { ...values, refresh_interval: values.refresh_interval ?? 3600 })
      message.success('订阅源已创建')
      setOpen(false)
      form.resetFields()
      void load()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const refresh = async (record: Source) => {
    try {
      const { data } = await api.post(`/sources/${record.id}/refresh`)
      message.info('刷新任务已提交')
      pollJob(data.job_id, (job) => {
        if (job.status === 'succeeded') {
          message.success(`刷新完成：解析 ${job.result?.parsed_count ?? 0}，新增 ${job.result?.created_count ?? 0}`)
        } else {
          message.error(job.error_message || '刷新失败')
        }
        void load()
      })
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const showRuns = async (record: Source) => {
    setActiveSource(record)
    setRunsOpen(true)
    try {
      const { data } = await api.get(`/sources/${record.id}/runs`, { params: { page: 1, page_size: 50 } })
      setRuns(data.items)
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">订阅源</h1>
          <div className="page-sub">导入外部订阅 URL 或粘贴文本，解析后进入统一节点池</div>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>新增订阅源</Button>
        </Space>
      </div>
      <Card className="stat-card">
        <Table
          rowKey="id"
          loading={loading}
          dataSource={rows}
          pagination={{ current: page, total, pageSize: 20, onChange: setPage }}
          columns={[
            { title: '名称', dataIndex: 'name', render: (v, r) => <div><div style={{ fontWeight: 600 }}>{v}</div><div className="mono" style={{ color: '#8c8c8c' }}>{r.url_masked || r.source_type}</div></div> },
            { title: '类型', dataIndex: 'source_type', width: 90, render: (v) => <Tag>{v}</Tag> },
            { title: '刷新周期', dataIndex: 'refresh_interval', width: 110, render: (v) => `${Math.round(v / 60)} 分钟` },
            { title: '状态', dataIndex: 'enabled', width: 90, render: (v) => <Tag color={v ? 'success' : 'default'}>{v ? '启用' : '停用'}</Tag> },
            {
              title: '最近结果', width: 200,
              render: (_, r) => r.last_error_code
                ? <Tooltip title={r.last_error_message}><Tag color="error">{r.last_error_code}</Tag></Tooltip>
                : r.last_success_at ? <span style={{ color: '#52c41a' }}>{new Date(r.last_success_at).toLocaleString()}</span> : <span style={{ color: '#bfbfbf' }}>尚未刷新</span>,
            },
            {
              title: '操作', width: 200,
              render: (_, r) => (
                <Space>
                  <Button size="small" icon={<ReloadOutlined />} onClick={() => void refresh(r)}>刷新</Button>
                  <Button size="small" icon={<HistoryOutlined />} onClick={() => void showRuns(r)}>历史</Button>
                  <Popconfirm title="确定删除该订阅源？" onConfirm={async () => { try { await api.delete(`/sources/${r.id}`); message.success('已删除'); void load() } catch (err) { message.error(errorMessage(err)) }}}><Button size="small" danger icon={<DeleteOutlined />}>删除</Button></Popconfirm>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal title="新增订阅源" open={open} onCancel={() => setOpen(false)} onOk={() => void submit()} okText="创建">
        <Form form={form} layout="vertical" initialValues={{ source_type: 'url', refresh_interval: 3600, enabled: true }}>
          <Form.Item name="name" label="名称" rules={[{ required: true }]}><Input placeholder="例如：机场 A" /></Form.Item>
          <Form.Item name="source_type" label="类型">
            <Select options={[{ value: 'url', label: '远程 URL' }, { value: 'text', label: '粘贴文本' }]} />
          </Form.Item>
          <Form.Item noStyle shouldUpdate={(a, b) => a.source_type !== b.source_type}>
            {({ getFieldValue }) => getFieldValue('source_type') === 'url'
              ? <Form.Item name="url" label="订阅 URL" rules={[{ required: true }]}><Input placeholder="https://..." /></Form.Item>
              : <Form.Item name="content" label="订阅内容" rules={[{ required: true }]}><Input.TextArea rows={6} placeholder="粘贴 Base64 / URI 列表 / Clash YAML" /></Form.Item>}
          </Form.Item>
          <Form.Item name="refresh_interval" label="刷新周期（秒）"><InputNumber min={60} max={604800} style={{ width: '100%' }} /></Form.Item>
          <Form.Item name="enabled" label="启用" valuePropName="checked"><Switch /></Form.Item>
        </Form>
      </Modal>

      <Drawer title={`刷新历史 · ${activeSource?.name ?? ''}`} open={runsOpen} onClose={() => setRunsOpen(false)} width={720}>
        <Table
          rowKey="id"
          size="small"
          dataSource={runs}
          pagination={false}
          columns={[
            { title: '状态', dataIndex: 'status', render: (v) => <Tag color={v === 'succeeded' ? 'success' : v === 'partial' ? 'warning' : 'error'}>{v}</Tag> },
            { title: 'HTTP', dataIndex: 'http_status', width: 70 },
            { title: '解析/失败', render: (_, r) => `${r.parsed_count} / ${r.failed_count}` },
            { title: '新增/已见', render: (_, r) => `${r.created_count} / ${r.updated_count}` },
            { title: '错误', dataIndex: 'error_code', render: (v, r) => v ? <Tooltip title={r.error_message}><Tag color="error">{v}</Tag></Tooltip> : '-' },
            { title: '时间', dataIndex: 'started_at', render: (v) => v ? new Date(v).toLocaleString() : '-' },
          ]}
        />
      </Drawer>
    </div>
  )
}


