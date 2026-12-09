import { useEffect, useState } from 'react'
import { Button, Card, Form, Input, Modal, Select, Space, Table, Tag, message } from 'antd'
import { PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api/client'
import type { User } from '../types'

export function UsersPage() {
  const [rows, setRows] = useState<User[]>([])
  const [total, setTotal] = useState(0)
  const [open, setOpen] = useState(false)
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const { data } = await api.get('/users', { params: { page: 1, page_size: 50 } })
      setRows(data.items)
      setTotal(data.total)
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
      await api.post('/users', values)
      message.success('用户已创建')
      setOpen(false)
      form.resetFields()
      void load()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">用户管理</h1>
          <div className="page-sub">账号、RBAC 角色与面板客户端映射入口</div>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>新建用户</Button>
        </Space>
      </div>
      <Card className="stat-card">
        <Table
          rowKey="id" loading={loading} dataSource={rows} pagination={{ total, pageSize: 50 }}
          columns={[
            { title: '邮箱', dataIndex: 'email', render: (v, r) => <div><div style={{ fontWeight: 600 }}>{v}</div><div style={{ color: '#8c8c8c', fontSize: 12 }}>{r.display_name}</div></div> },
            { title: '角色', dataIndex: 'roles', render: (roles: string[]) => roles.map((r) => <Tag key={r} color="blue">{r}</Tag>) },
            { title: '状态', dataIndex: 'status', render: (v) => <Tag color={v === 'active' ? 'success' : 'error'}>{v}</Tag> },
            { title: '最后登录', dataIndex: 'last_login_at', render: (v) => v ? new Date(v).toLocaleString() : '-' },
          ]}
        />
      </Card>
      <Modal title="新建用户" open={open} onCancel={() => setOpen(false)} onOk={() => void submit()}>
        <Form form={form} layout="vertical" initialValues={{ role: 'user' }}>
          <Form.Item name="email" label="邮箱" rules={[{ required: true, type: 'email' }]}><Input /></Form.Item>
          <Form.Item name="display_name" label="显示名"><Input /></Form.Item>
          <Form.Item name="password" label="初始密码" rules={[{ required: true, min: 8 }]}><Input.Password /></Form.Item>
          <Form.Item name="role" label="角色"><Select options={['user', 'readonly_ops', 'ops_admin', 'super_admin'].map((r) => ({ value: r, label: r }))} /></Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
