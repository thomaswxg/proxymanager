import { useEffect, useState } from 'react'
import { Button, Card, Form, Input, InputNumber, Modal, Popconfirm, Select, Space, Table, Tag, message } from 'antd'
import { DeleteOutlined, EditOutlined, PlusOutlined, ReloadOutlined, UserAddOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api/client'
import type { Plan } from '../types'

export function PlansPage() {
  const [rows, setRows] = useState<Plan[]>([])
  const [open, setOpen] = useState(false)
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const { data } = await api.get('/plans', { params: { page: 1, page_size: 50 } })
      setRows(data.items)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { void load() }, [])

  const [editing, setEditing] = useState<Plan | null>(null)
  const [grantOpen, setGrantOpen] = useState(false)
  const [grantForm] = Form.useForm()

  const remove = async (record: Plan) => {
    try {
      await api.delete(`/plans/${record.id}`)
      message.success('套餐已删除')
      void load()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const startEdit = (record: Plan) => {
    setEditing(record)
    setOpen(true)
    form.setFieldsValue({ ...record, description: record.description ?? '' })
  }

  const submit = async () => {
    const values = await form.validateFields()
    try {
      if (editing) {
        await api.patch(`/plans/${editing.id}`, values)
        message.success('套餐已更新（生成新版本快照）')
      } else {
        await api.post('/plans', values)
        message.success('套餐已创建')
      }
      setOpen(false)
      setEditing(null)
      form.resetFields()
      void load()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const grant = async () => {
    const values = await grantForm.validateFields()
    try {
      await api.post('/subscriptions/grant', { ...values, plan_id: editing!.id })
      message.success('订阅已授予')
      setGrantOpen(false)
      grantForm.resetFields()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">套餐管理</h1>
          <div className="page-sub">价格使用最小货币单位整数；流量使用 bytes；已发布修改会生成新版本快照</div>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => { setEditing(null); setOpen(true); form.resetFields() }}>新建套餐</Button>
        </Space>
      </div>
      <Card className="stat-card">
        <Table
          rowKey="id" loading={loading} dataSource={rows} pagination={false}
          columns={[
            { title: '套餐', dataIndex: 'name', render: (v, r) => <div><div style={{ fontWeight: 600 }}>{v}</div><div style={{ color: '#8c8c8c', fontSize: 12 }}>{r.description}</div></div> },
            { title: '价格', dataIndex: 'amount_minor', render: (v, r) => `¥${(v / 100).toFixed(2)} ${r.currency}` },
            { title: '期限', dataIndex: 'duration_days', render: (v) => `${v} 天` },
            { title: '流量', dataIndex: 'traffic_limit_bytes', render: (v) => v ? `${(v / 1024 / 1024 / 1024).toFixed(1)} GB` : '不限' },
            { title: '速率', dataIndex: 'speed_limit_mbps', render: (v) => v ? `${v} Mbps` : '-' },
            { title: '状态', dataIndex: 'status', render: (v) => <Tag color={v === 'active' ? 'success' : 'default'}>{v}</Tag> },
            {
              title: '操作', width: 230,
              render: (_, r: Plan) => (
                <Space>
                  <Button size="small" icon={<EditOutlined />} onClick={() => startEdit(r)}>编辑</Button>
                  <Popconfirm title="确定删除该套餐？" onConfirm={() => void remove(r)}><Button size="small" danger icon={<DeleteOutlined />}>删除</Button></Popconfirm>
                  <Button size="small" icon={<UserAddOutlined />} onClick={() => { setEditing(r); setGrantOpen(true) }}>授权</Button>
                </Space>
              ),
            },
          ]}
        />
      </Card>
      <Modal title={editing ? '编辑套餐' : '新建套餐'} open={open} onCancel={() => setOpen(false)} onOk={() => void submit()} width={560}>
        <Form form={form} layout="vertical" initialValues={{ duration_days: 30, amount_minor: 1000, currency: 'CNY', status: 'active' }}>
          <Form.Item name="name" label="名称" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="description" label="描述"><Input /></Form.Item>
          <Space style={{ width: '100%' }} size="middle">
            <Form.Item name="duration_days" label="天数" style={{ flex: 1 }}><InputNumber min={1} style={{ width: '100%' }} /></Form.Item>
            <Form.Item name="amount_minor" label="价格（分）" style={{ flex: 1 }}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item>
          </Space>
          <Space style={{ width: '100%' }} size="middle">
            <Form.Item name="traffic_limit_bytes" label="流量（bytes，留空不限）" style={{ flex: 1 }}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item>
            <Form.Item name="speed_limit_mbps" label="速率 Mbps" style={{ flex: 1 }}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item>
          </Space>
          <Form.Item name="currency" label="币种"><Input /></Form.Item>
        </Form>
      </Modal>
      <Modal title="授权用户订阅" open={grantOpen} onCancel={() => setGrantOpen(false)} onOk={() => void grant()} okText="授予">
        <Form form={grantForm} layout="vertical">
          <Form.Item name="user_id" label="用户 ID" rules={[{ required: true }]}><Input placeholder="在用户管理页复制用户 ID" /></Form.Item>
          <Form.Item name="node_ids" label="节点范围（留空为全部）"><Select mode="tags" open={false} /></Form.Item>
          <Form.Item name="group_ids" label="分组（留空为全部）"><Select mode="tags" open={false} /></Form.Item>
        </Form>
      </Modal>
    </div>
  )
}







