import { useEffect, useState } from 'react'
import { Alert, Button, Card, Form, Input, Modal, Space, Table, Tag, message } from 'antd'
import { KeyOutlined, LockOutlined, ReloadOutlined, SafetyOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api/client'
import { useAuth } from '../stores/auth'

interface SettingRow { key: string; updated_at?: string; updated_by?: string }

export function SettingsPage() {
  const { user } = useAuth()
  const [rows, setRows] = useState<SettingRow[]>([])
  const [health, setHealth] = useState<string>('')
  const [logs, setLogs] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [rotateOpen, setRotateOpen] = useState<SettingRow | null>(null)
  const [pwdOpen, setPwdOpen] = useState(false)
  const [rotateForm] = Form.useForm()
  const [pwdForm] = Form.useForm()

  const load = async () => {
    setLoading(true)
    try {
      const [logRes, healthRes, setRes] = await Promise.all([
        api.get('/audit-logs', { params: { page: 1, page_size: 30 } }),
        api.get('/health'),
        api.get('/admin/settings'),
      ])
      setLogs(logRes.data.items)
      setHealth(JSON.stringify(healthRes.data))
      setRows(setRes.data.items)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { void load() }, [])

  const rotate = async () => {
    const values = await rotateForm.validateFields()
    try {
      await api.put(`/admin/settings/${(rotateOpen as any).key}`, { key: (rotateOpen as any).key, ...values })
      message.success('已保存，重启服务后生效')
      setRotateOpen(null)
      rotateForm.resetFields()
      void load()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const changePwd = async () => {
    const values = await pwdForm.validateFields()
    try {
      await api.post('/auth/change-password', values)
      message.success('密码已修改')
      setPwdOpen(false)
      pwdForm.resetFields()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const labels: Record<string, string> = {
    secret_key: 'SECRET_KEY（JWT 签名密钥）',
    encryption_key: 'ENCRYPTION_KEY（凭据加密密钥）',
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">系统设置</h1>
          <div className="page-sub">安全基线、任务与审计日志</div>
        </div>
        <Space>
          <Button icon={<LockOutlined />} onClick={() => setPwdOpen(true)}>修改我的密码</Button>
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
        </Space>
      </div>
      <Alert
        type="warning" showIcon style={{ marginBottom: 16 }}
        message="生产部署前必须完成"
        description="在下方修改 SECRET_KEY / ENCRYPTION_KEY / 管理员密码；配置 HTTPS、出站白名单、数据库备份与监控。"
      />
      <Card className="stat-card" title="密钥管理（写入数据库覆盖环境变量，重启生效）" style={{ marginBottom: 16 }}>
        <Table
          rowKey="key" loading={loading} dataSource={rows} pagination={false}
          columns={[
            { title: '设置项', dataIndex: 'key', render: (v) => labels[v] ?? v },
            { title: '最近修改', dataIndex: 'updated_at', render: (v) => v ? new Date(v).toLocaleString() : '从未（使用环境变量默认值）' },
            { title: '修改人', dataIndex: 'updated_by', render: (v) => v || '-' },
            {
              title: '操作', width: 120,
              render: (_, r) => (
                <Button size="small" icon={<KeyOutlined />} onClick={() => setRotateOpen(r)}>更换</Button>
              ),
            },
          ]}
        />
      </Card>
      <Card className="stat-card" title="服务健康" style={{ marginBottom: 16 }}>
        <pre className="code-preview">{health || '加载中...'}</pre>
      </Card>
      <Card className="stat-card" title="审计日志">
        <Table
          rowKey="id" size="small" dataSource={logs} pagination={{ pageSize: 10 }}
          columns={[
            { title: '动作', dataIndex: 'action', render: (v) => <Tag>{v}</Tag> },
            { title: '操作者', dataIndex: 'actor_email', render: (v) => v || 'system' },
            { title: '资源', render: (_, r) => `${r.resource_type || '-'} ${r.resource_id || ''}` },
            { title: '时间', dataIndex: 'created_at', render: (v) => v ? new Date(v).toLocaleString() : '-' },
          ]}
        />
      </Card>

      <Modal
        title={`更换 ${(rotateOpen as any)?.key ? labels[(rotateOpen as any).key] ?? '' : ''}`}
        open={!!rotateOpen}
        onCancel={() => { setRotateOpen(null); rotateForm.resetFields() }}
        onOk={() => void rotate()} okText="保存"
      >
        <Alert type="warning" showIcon style={{ marginBottom: 16 }}
          message={((rotateOpen as any)?.key === 'encryption_key')
            ? '更换 ENCRYPTION_KEY 后，已加密的面板凭据与订阅 URL 将无法解密，需要重新录入。'
            : '更换 SECRET_KEY 后，所有已登录用户的 token 将立即失效，需要重新登录。'} />
        <Form form={rotateForm} layout="vertical">
          <Form.Item name="value" label="新密钥（至少 16 位，建议随机 32+ 字符）" rules={[{ required: true, min: 16 }]}>
            <Input.Password prefix={<SafetyOutlined />} placeholder="粘贴或生成新密钥" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal title="修改我的密码" open={pwdOpen} onCancel={() => { setPwdOpen(false); pwdForm.resetFields() }} onOk={() => void changePwd()} okText="确认修改">
        <Form form={pwdForm} layout="vertical">
          <Form.Item name="current_password" label="当前密码" rules={[{ required: true }]}><Input.Password /></Form.Item>
          <Form.Item name="new_password" label="新密码（至少 8 位）" rules={[{ required: true, min: 8 }]}><Input.Password /></Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

