import { useMemo } from 'react'
import { Avatar, Dropdown, Layout, Menu, Tag } from 'antd'
import {
  AppstoreOutlined,
  CloudServerOutlined,
  DashboardOutlined,
  LogoutOutlined,
  NodeIndexOutlined,
  PayCircleOutlined,
  SettingOutlined,
  SwapOutlined,
  TeamOutlined,
  ThunderboltOutlined,
  UserOutlined,
} from '@ant-design/icons'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../stores/auth'

const { Header, Sider, Content } = Layout

const adminItems = [
  { key: '/', icon: <DashboardOutlined />, label: <Link to="/">总览</Link> },
  { key: '/sources', icon: <CloudServerOutlined />, label: <Link to="/sources">订阅源</Link> },
  { key: '/nodes', icon: <NodeIndexOutlined />, label: <Link to="/nodes">节点管理</Link> },
  { key: '/convert', icon: <SwapOutlined />, label: <Link to="/convert">配置转换</Link> },
  { key: '/panels', icon: <AppstoreOutlined />, label: <Link to="/panels">3X-UI 面板</Link> },
  { key: '/users', icon: <TeamOutlined />, label: <Link to="/users">用户管理</Link> },
  { key: '/plans', icon: <ThunderboltOutlined />, label: <Link to="/plans">套餐管理</Link> },
  { key: '/orders', icon: <PayCircleOutlined />, label: <Link to="/orders">订单管理</Link> },
  { key: '/settings', icon: <SettingOutlined />, label: <Link to="/settings">系统设置</Link> },
]

const userItems = [
  { key: '/portal', icon: <DashboardOutlined />, label: <Link to="/portal">我的总览</Link> },
  { key: '/portal/subscription', icon: <NodeIndexOutlined />, label: <Link to="/portal/subscription">我的订阅</Link> },
  { key: '/portal/orders', icon: <PayCircleOutlined />, label: <Link to="/portal/orders">我的账单</Link> },
]

export function AppLayout() {
  const { user, logout, isAdmin } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()

  const items = useMemo(() => (isAdmin ? adminItems : userItems), [isAdmin])
  const selected = useMemo(() => {
    const found = [...adminItems, ...userItems]
      .filter((i) => location.pathname === i.key || (i.key !== '/' && location.pathname.startsWith(i.key)))
      .sort((a, b) => b.key.length - a.key.length)[0]
    return found ? [found.key] : ['/']
  }, [location.pathname])

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider width={236} theme="dark" breakpoint="lg" collapsedWidth={0}>
        <div className="side-logo">
          <ThunderboltOutlined />
          <span>ProxyManager</span>
        </div>
        <Menu theme="dark" mode="inline" selectedKeys={selected} items={items} />
        <div style={{ padding: 16, color: 'rgba(255,255,255,0.45)', fontSize: 12, position: 'absolute', bottom: 0 }}>
          v0.1.0 · {isAdmin ? '管理后台' : '用户门户'}
        </div>
      </Sider>
      <Layout>
        <Header style={{ background: '#fff', padding: '0 24px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', boxShadow: '0 1px 4px rgba(15,23,42,0.06)' }}>
          <div style={{ fontWeight: 600 }}>代理订阅与节点管理平台</div>
          <Dropdown
            menu={{
              items: [
                ...(isAdmin ? [] : [{ key: 'portal', icon: <UserOutlined />, label: <Link to="/portal">用户门户</Link> }]),
                { key: 'logout', icon: <LogoutOutlined />, label: '退出登录', onClick: () => { logout(); navigate('/login') } },
              ],
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, cursor: 'pointer' }}>
              <Avatar size={32} style={{ background: '#1677ff' }}>{(user?.display_name || user?.email || 'U')[0]}</Avatar>
              <div style={{ lineHeight: 1.25 }}>
                <div style={{ fontSize: 13, fontWeight: 600 }}>{user?.display_name || user?.email}</div>
                <Tag color={isAdmin ? 'blue' : 'green'} style={{ marginTop: 2 }}>
                  {(user?.roles || []).join(', ')}
                </Tag>
              </div>
            </div>
          </Dropdown>
        </Header>
        <Content style={{ padding: 24 }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}
