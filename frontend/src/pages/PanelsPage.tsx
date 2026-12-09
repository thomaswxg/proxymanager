import { useEffect, useState } from 'react'
import { Button, Card, Form, Input, InputNumber, Modal, Select, Space, Switch, Table, Tag, message } from 'antd'
import { PlusOutlined, ReloadOutlined, ApiOutlined, SyncOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api/client'
import { pollJob } from '../components/hooks'
import type { Panel } from '../types'

export function PanelsPage() {
  const [rows, setRows] = useState<Panel[]>([])
  const [loading, setLoading] = useState(false)
  const [open, setOpen] = useState(false)
  const [form] = Form.useForm()
  const [clients, setClients] = useState<any[]>([])
  const [active, setActive] = useState<Panel | null>(null)

  const load = async () => {
    setLoading(true)
    try {
      const { data } = await api.get('/panels', { params: { page: 1, page_size: 50 } })
      setRows(data.items)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { void load() }, [])

  const submit = async () => {
    const values = await form.validateFields()
    try {
      await api.post('/panels', values)
      message.success('面板已登记')
      setOpen(false)
      form.resetFields()
      void load()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const test = async (panel: Panel) => {
    try {
      const { data } = await api.post(`/panels/${panel.id}/test`)
      if (data.auth_ok) message.success(`连接成功${data.version ? ` · v${data.version}` : ''}`)
      else message.error(`DNS ${data.dns_ok ? '✓' : '✗'} / TLS ${data.tls_ok ? '✓' : '✗'} / 认证 ${data.auth_ok ? '✓' : '✗'}：${data.error || ''}`)
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const sync = async (panel: Panel) => {
    try {
      const { data } = await api.post(`/panels/${panel.id}/sync`)
      message.info('同步任务已提交')
      pollJob(data.job_id, (job) => {
        if (job.status === 'succeeded') message.success(`同步完成：入站 ${job.result?.inbounds ?? 0}，客户端 ${job.result?.clients ?? 0}`)
        else message.error(job.error_message || '同步失败')
        void load()
      })
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const showClients = async (panel: Panel) => {
    setActive(panel)
    try {
      const { data } = await api.get(`/panels/${panel.id}/clients`, { params: { page: 1, page_size: 100 } })
      setClients(data.items)
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">3X-UI 面板</h1>
          <div className="page-sub">只读同步优先；凭据加密存储，后台任务异步执行</div>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>登记面板</Button>
        </Space>
      </div>
      <Card className="stat-card">
        <Table
          rowKey="id" loading={loading} dataSource={rows} pagination={false}
          columns={[
            { title: '名称', dataIndex: 'name', render: (v, r) => <div><div style={{ fontWeight: 600 }}>{v}</div><div className="mono" style={{ color: '#8c8c8c' }}>{r.base_url}</div></div> },
            { title: '版本', dataIndex: 'version', width: 100, render: (v) => v ? <Tag color="blue">{v}</Tag> : '-' },
            { title: '模式', width: 100, render: (_, r) => <Tag color={r.readonly ? 'success' : 'error'}>{r.readonly ? '只读' : '读写'}</Tag> },
            { title: '状态', width: 90, render: (_, r) => r.enabled ? <Tag color="success">启用</Tag> : <Tag>停用</Tag> },
            { title: '最近同步', dataIndex: 'last_sync_at', render: (v: string) => v ? new Date(v).toLocaleString() : '-' },
            { title: '错误', dataIndex: 'last_error', render: (v: string) => v ? <Tag color="error">{v.slice(0, 30)}</Tag> : '-' },
            {
              title: '操作', width: 240,
              render: (_, r) => (
                <Space>
                  <Button size="small" icon={<ApiOutlined />} onClick={() => void test(r)}>测试</Button>
                  <Button size="small" icon={<SyncOutlined />} onClick={() => void sync(r)}>同步</Button>
                  <Button size="small" onClick={() => void showClients(r)}>客户端</Button>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal title="登记 3X-UI 面板" open={open} onCancel={() => setOpen(false)} onOk={() => void submit()} width={560}>
        <Form form={form} layout="vertical" initialValues={{ auth_mode: 'bearer_token', tls_verify: true, timeout_seconds: 15 }}>
          <Form.Item name="name" label="名称" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="base_url" label="基础地址" rules={[{ required: true }]}><Input placeholder="https://panel.example.com:2053" /></Form.Item>
          <Form.Item name="auth_mode" label="认证方式"><Select options={[{ value: 'bearer_token', label: 'Bearer Token' }, { value: 'session_cookie', label: '账号密码（JSON）' }]} /></Form.Item>
          <Form.Item name="credential" label="凭据" extra={"bearer_token 填 API Token；session_cookie 填 JSON：{\"username\":\"...\",\"password\":\"...\"}"}>
            <Input.Password />
          </Form.Item>
          <Form.Item name="tls_verify" label="校验 TLS 证书" valuePropName="checked"><Switch /></Form.Item>
          <Form.Item name="timeout_seconds" label="超时（秒）"><InputNumber min={3} max={60} style={{ width: '100%' }} /></Form.Item>
        </Form>
      </Modal>

      {active && (
        <Card title={`客户端 · ${active.name}`} className="stat-card" style={{ marginTop: 16 }}>
          <Table
            rowKey="id" size="small" dataSource={clients} pagination={false}
            columns={[
              { title: '邮箱/标识', dataIndex: 'email' },
              { title: '启用', dataIndex: 'enabled', render: (v) => <Tag color={v ? 'success' : 'default'}>{String(v)}</Tag> },
              { title: '到期', dataIndex: 'expiry_at', render: (v) => v ? new Date(v).toLocaleDateString() : '-' },
              { title: '已用', render: (_, r) => `${((r.last_seen_up + r.last_seen_down) / 1024 / 1024).toFixed(1)} MB` },
              { title: 'Epoch', dataIndex: 'counter_epoch' },
            ]}
          />
        </Card>
      )}
    </div>
  )
}

