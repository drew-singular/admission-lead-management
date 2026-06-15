import { useEffect, useState, useCallback, type ReactNode } from 'react'
import { Outlet, useNavigate, useLocation } from 'react-router-dom'
import { Layout, Menu, Button, Typography, Space, Tag, Badge, Drawer, List, Empty } from 'antd'
import {
  AppstoreOutlined,
  UnorderedListOutlined,
  DashboardOutlined,
  LogoutOutlined,
  DeleteOutlined,
  BellOutlined,
} from '@ant-design/icons'
import { useAuth } from '../contexts/AuthContext'
import {
  getPendingApprovalsCount,
  getUnreadNotificationCount,
  getNotifications,
  markNotificationRead,
  markAllNotificationsRead,
  type NotificationItem,
} from '../api/client'

const { Header, Content } = Layout
const { Text } = Typography

export default function AppLayout() {
  const navigate = useNavigate()
  const location = useLocation()
  const { user, logout, pendingCountVersion } = useAuth()
  const [pendingCount, setPendingCount] = useState(0)
  const [notifCount, setNotifCount] = useState(0)
  const [notifOpen, setNotifOpen] = useState(false)
  const [notifications, setNotifications] = useState<NotificationItem[]>([])
  const [notifLoading, setNotifLoading] = useState(false)

  // Fetch pending approvals count for managers
  useEffect(() => {
    if (user?.role === 'manager') {
      getPendingApprovalsCount()
        .then((res) => setPendingCount(res.count))
        .catch(() => setPendingCount(0))
    }
  }, [user, pendingCountVersion])

  // Fetch unread notification count for all users
  const fetchNotifCount = useCallback(() => {
    if (user) {
      getUnreadNotificationCount()
        .then((res) => setNotifCount(res.count))
        .catch(() => setNotifCount(0))
    }
  }, [user])

  useEffect(() => {
    fetchNotifCount()
    const interval = setInterval(fetchNotifCount, 30000) // poll every 30s
    return () => clearInterval(interval)
  }, [fetchNotifCount])

  // Open notification drawer
  const openNotifications = async () => {
    setNotifOpen(true)
    setNotifLoading(true)
    try {
      const res = await getNotifications({ page: 1, size: 50 })
      setNotifications(res.items)
    } catch {
      // ignore
    } finally {
      setNotifLoading(false)
    }
  }

  // Mark single notification as read
  const handleMarkRead = async (id: string) => {
    try {
      await markNotificationRead(id)
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true } : n))
      )
      fetchNotifCount()
    } catch {
      // ignore
    }
  }

  // Mark all as read
  const handleMarkAllRead = async () => {
    try {
      await markAllNotificationsRead()
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })))
      fetchNotifCount()
    } catch {
      // ignore
    }
  }

  const currentPath = location.pathname.startsWith('/dashboard')
    ? '/dashboard'
    : location.pathname.startsWith('/my-leads')
    ? '/my-leads'
    : location.pathname.startsWith('/recycle-bin')
    ? '/recycle-bin'
    : '/pool'

  const menuLabel = (text: string) => <span style={{ color: '#fff' }}>{text}</span>

  const menuItems: { key: string; icon: ReactNode; label: ReactNode }[] = [
    { key: '/pool', icon: <AppstoreOutlined />, label: menuLabel('公海抢单') },
    { key: '/my-leads', icon: <UnorderedListOutlined />, label: menuLabel('我的线索') },
  ]

  // Manager also sees dashboard
  if (user?.role === 'manager') {
    menuItems.push({
      key: '/dashboard',
      icon: <DashboardOutlined />,
      label: (
        <Badge count={pendingCount} size="small" offset={[6, -4]}>
          {menuLabel('主管看板')}
        </Badge>
      ),
    })
    menuItems.push({
      key: '/recycle-bin',
      icon: <DeleteOutlined />,
      label: menuLabel('回收站'),
    })
  }

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '0 24px',
          background: '#001529',
        }}
      >
        <Space>
          {/* 🌟 修改点：替换为 logo.png 图片 */}
          <div style={{ display: 'flex', alignItems: 'center' }}>
            <img
              src="/logo.png"
              alt="Logo"
              style={{
                width: 32, // 调整 Logo 大小，可根据实际情况修改
                height: 32,
                marginRight: 12, // 增加 Logo 和文字的间距
                objectFit: 'contain' // 保持图片比例
              }}
            />
            <Text strong style={{ color: '#fff', fontSize: 22 }}> {/* 增大字体到 22px */}
              招生线索管理系统
            </Text>
          </div>
        </Space>

        <Space>
          <Menu
            theme="dark"
            mode="horizontal"
            selectedKeys={[currentPath]}
            items={menuItems}
            onClick={({ key }) => navigate(key)}
            style={{ flex: 1, minWidth: 400 }}
          />
        </Space>

        <Space>
          <Badge count={notifCount} size="small">
            <Button
              type="text"
              icon={<BellOutlined />}
              onClick={openNotifications}
              style={{ color: '#fff' }}
            />
          </Badge>
          <Tag color="blue">{user?.name}</Tag>
          <Tag color={user?.role === 'manager' ? 'gold' : 'green'}>
            {user?.role === 'manager' ? '主管' : '销售'}
          </Tag>
          <Button
            type="text"
            icon={<LogoutOutlined />}
            onClick={handleLogout}
            style={{ color: '#fff' }}
          >
            退出
          </Button>
        </Space>
      </Header>

      <Content style={{ padding: 24, maxWidth: 1400, margin: '0 auto', width: '100%' }}>
        <Outlet />
      </Content>

      {/* Notification Drawer */}
      <Drawer
        title={
          <Space style={{ width: '100%', justifyContent: 'space-between' }}>
            <span>🔔 消息通知</span>
            {notifCount > 0 && (
              <Button type="link" size="small" onClick={handleMarkAllRead}>
                全部已读
              </Button>
            )}
          </Space>
        }
        placement="right"
        open={notifOpen}
        onClose={() => setNotifOpen(false)}
        width={400}
      >
        {notifications.length > 0 ? (
          <List
            loading={notifLoading}
            dataSource={notifications}
            renderItem={(item) => (
              <List.Item
                style={{
                  background: item.is_read ? 'transparent' : '#e6f7ff',
                  padding: '12px',
                  borderRadius: 4,
                  marginBottom: 8,
                  cursor: item.is_read ? 'default' : 'pointer',
                }}
                onClick={() => !item.is_read && handleMarkRead(item.id)}
              >
                <List.Item.Meta
                  title={
                    <Space>
                      {!item.is_read && <Badge status="processing" />}
                      <span>{item.message}</span>
                    </Space>
                  }
                  description={
                    <span style={{ fontSize: 12, color: '#999' }}>
                      {new Date(item.created_at).toLocaleString('zh-CN')}
                    </span>
                  }
                />
              </List.Item>
            )}
          />
        ) : (
          <Empty description="暂无消息" />
        )}
      </Drawer>
    </Layout>
  )
}
