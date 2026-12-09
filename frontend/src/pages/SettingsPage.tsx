import { useEffect, useState } from 'react'
import { Alert, Button, Card, Space, Table, Tag, message } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api/client'

export function SettingsPage() {
  const [logs, setLogs] = useState<any[]>([])
  const [health, setHealth] = useState<string>('')

  const load = async () => {
    try {
      const [logRes, healthRes] = await Promise.all([api.get('/audit-logs', { params: { page: 1, page_size: 30 } }), api.get('/health')])
      setLogs(logRes.data.items)
      setHealth(JSON.stringify(healthRes.data))
    } catch (err) {
      message.error(errorMessage(err))
    }
  }
  useEffect(() => { void load() }, [])

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">系统设置</h1>
          <div className="page-sub">安全基线、任务与审计日志；生产环境请替换默认密钥</div>
        </div>
        <Space><Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button></Space>
      </div>
      <Alert
        type="warning" showIcon style={{ marginBottom: 16 }}
        message="生产部署前必须完成"
        description="修改 SECRET_KEY / ENCRYPTION_KEY / 默认管理员密码；配置 HTTPS、出站白名单、数据库备份与监控。"
      />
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
    </div>
  )
}
