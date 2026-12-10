import { useState } from 'react'
import { Button, Card, Form, Input, Typography, message } from 'antd'
import { LockOutlined, MailOutlined } from '@ant-design/icons'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { api, errorMessage } from '../api/client'
import { useAuth } from '../stores/auth'

export function RegisterPage() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)

  if (user) return <Navigate to="/" replace />

  const onFinish = async (values: { email: string; password: string; display_name?: string }) => {
    setLoading(true)
    try {
      await api.post('/auth/register', values)
      await login(values.email, values.password)
      message.success('注册成功')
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
        <Card className="login-card" style={{ width: 420 }}>
          <Typography.Title level={4}>注册新账号</Typography.Title>
          <Form layout="vertical" onFinish={onFinish}>
            <Form.Item name="email" label="邮箱" rules={[{ required: true, type: 'email' }]}>
              <Input prefix={<MailOutlined />} placeholder="you@example.com" />
            </Form.Item>
            <Form.Item name="display_name" label="昵称（可选）">
              <Input placeholder="你的昵称" />
            </Form.Item>
            <Form.Item name="password" label="密码" rules={[{ required: true, min: 8, message: '密码至少 8 位' }]}>
              <Input.Password prefix={<LockOutlined />} placeholder="至少 8 位" />
            </Form.Item>
            <Button type="primary" htmlType="submit" block loading={loading}>注册并登录</Button>
          </Form>
          <div style={{ marginTop: 16, fontSize: 13 }}>
            已有账号？<Link to="/login">返回登录</Link>
          </div>
        </Card>
      </div>
    </div>
  )
}
