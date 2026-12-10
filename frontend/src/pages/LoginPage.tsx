import { useState } from 'react'
import { Button, Card, Form, Input, Typography, message } from 'antd'
import { LockOutlined, MailOutlined, ThunderboltOutlined } from '@ant-design/icons'
import { Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../stores/auth'
import { errorMessage } from '../api/client'

export function LoginPage() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)

  if (user) return <Navigate to="/" replace />

  const onFinish = async (values: { email: string; password: string }) => {
    setLoading(true)
    try {
      await login(values.email, values.password)
      message.success('登录成功')
      navigate('/')
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-bg">
      <div className="login-wrap">
        <div className="login-side">
          <div>
            <div className="brand-mark">P</div>
            <Typography.Title level={2} style={{ color: 'white', marginTop: 24 }}>
              把每一条订阅，
              <br />变成可运营的服务。
            </Typography.Title>
            <Typography.Paragraph style={{ color: 'rgba(255,255,255,0.72)', fontSize: 14 }}>
              订阅导入 · 节点统一 · 配置转换 · 3X-UI 多面板同步 · 套餐权益 · 订单支付
            </Typography.Paragraph>
          </div>
          <div>
            <div className="hero-badge"><ThunderboltOutlined /> 订阅导入 · 节点统一 · 配置转换</div>
            <div style={{ marginTop: 14, color: 'rgba(255,255,255,0.5)', fontSize: 12 }}>
              SSRF 防护 · 凭据加密 · RBAC · 幂等支付回调
            </div>
          </div>
        </div>
        <Card className="login-card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 24 }}>
            <div className="brand-mark">P</div>
            <div>
              <Typography.Title level={4} style={{ margin: 0 }}>ProxyManager</Typography.Title>
              <Typography.Text type="secondary">代理订阅与节点管理平台</Typography.Text>
            </div>
          </div>
          <Form layout="vertical" onFinish={onFinish} initialValues={{}}>
            <Form.Item name="email" label="邮箱" rules={[{ required: true, type: 'email' }]}>
              <Input prefix={<MailOutlined />} size="large" placeholder="you@example.com" />
            </Form.Item>
            <Form.Item name="password" label="密码" rules={[{ required: true, min: 6 }]}>
              <Input.Password prefix={<LockOutlined />} size="large" placeholder="请输入密码" />
            </Form.Item>
            <Button type="primary" htmlType="submit" size="large" block loading={loading}>登录</Button>
          <div style={{ marginTop: 12, display: 'flex', justifyContent: 'space-between', fontSize: 13 }}>
            <a onClick={() => navigate('/register')}>注册新账号</a>
            <a onClick={() => navigate('/forgot-password')}>忘记密码？</a>
          </div>
          </Form>
          <div style={{ marginTop: 16, fontSize: 12, color: '#8c8c8c' }}>
            首次使用请注册账号；忘记密码可通过注册邮箱重置
          </div>
        </Card>
      </div>
    </div>
  )
}





