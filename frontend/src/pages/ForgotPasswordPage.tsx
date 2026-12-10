import { useState } from 'react'
import { Button, Card, Form, Input, Typography, message } from 'antd'
import { MailOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { api, errorMessage } from '../api/client'

export function ForgotPasswordPage() {
  const [loading, setLoading] = useState(false)
  const [sent, setSent] = useState(false)
  const [token, setToken] = useState<string>('')

  const onFinish = async (values: { email: string }) => {
    setLoading(true)
    try {
      const { data } = await api.post('/auth/password-reset', values)
      setSent(true)
      if (data.reset_token) setToken(data.reset_token)
      message.success(data.message || '已提交')
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  const onReset = async (values: { token: string; new_password: string }) => {
    setLoading(true)
    try {
      await api.post('/auth/password-reset/confirm', values)
      message.success('密码已重置，请使用新密码登录')
      setSent(false)
      setToken('')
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
          <Typography.Title level={4}>重置密码</Typography.Title>
          {!sent ? (
            <Form layout="vertical" onFinish={onFinish}>
              <Form.Item name="email" label="注册邮箱" rules={[{ required: true, type: 'email' }]}>
                <Input prefix={<MailOutlined />} placeholder="you@example.com" />
              </Form.Item>
              <Button type="primary" htmlType="submit" block loading={loading}>获取重置令牌</Button>
            </Form>
          ) : (
            <Form layout="vertical" onFinish={onReset} initialValues={token ? { token } : {}}>
              <Form.Item name="token" label="重置令牌" rules={[{ required: true }]}>
                <Input placeholder="粘贴收到的重置令牌" />
              </Form.Item>
              <Form.Item name="new_password" label="新密码" rules={[{ required: true, min: 8 }]}>
                <Input.Password placeholder="至少 8 位" />
              </Form.Item>
              <Button type="primary" htmlType="submit" block loading={loading}>重置密码</Button>
            </Form>
          )}
          <div style={{ marginTop: 16, fontSize: 13 }}>
            <Link to="/login">返回登录</Link>
          </div>
        </Card>
      </div>
    </div>
  )
}
