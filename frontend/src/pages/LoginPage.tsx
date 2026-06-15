import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Card, Form, Input, Button, Typography, message, Space, Modal } from 'antd'
import { UserOutlined, LockOutlined, UserAddOutlined } from '@ant-design/icons'
import { useAuth } from '../contexts/AuthContext'
import { login, register, ApiException } from '../api/client'

const { Title, Text } = Typography

export default function LoginPage() {
  const [loading, setLoading] = useState(false)
  const [registerOpen, setRegisterOpen] = useState(false)
  const [registerLoading, setRegisterLoading] = useState(false)
  const [registerForm] = Form.useForm()
  const navigate = useNavigate()
  const { login: authLogin, isAuthenticated } = useAuth()

  // Already logged in → redirect
  if (isAuthenticated) {
    navigate('/pool', { replace: true })
    return null
  }

  const onFinish = async (values: { email: string; password: string }) => {
    setLoading(true)
    try {
      const result = await login(values)
      authLogin(result.user, result.access_token)
      message.success(`欢迎回来，${result.user.name}！`)
      navigate('/pool', { replace: true })
    } catch (err) {
      if (err instanceof ApiException) {
        message.error(err.message)
      } else {
        message.error('登录失败，请重试')
      }
    } finally {
      setLoading(false)
    }
  }

  const handleRegister = async (values: { name: string; email: string; password: string }) => {
    setRegisterLoading(true)
    try {
      const result = await register(values)
      message.success(result.message)
      setRegisterOpen(false)
      registerForm.resetFields()
    } catch (err) {
      if (err instanceof ApiException) {
        message.error(err.message)
      } else {
        message.error('注册失败，请重试')
      }
    } finally {
      setRegisterLoading(false)
    }
  }

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
      }}
    >
      <Card style={{ width: 420, boxShadow: '0 8px 24px rgba(0,0,0,0.15)' }}>
        <Space direction="vertical" size="large" style={{ width: '100%' }}>
          <div style={{ textAlign: 'center' }}>
            {/* 🌟 修改点：替换为 logo.png 图片 + 艺术字标题 */}
            <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'center' }}>
              <img
                src="/logo.png"
                alt="Logo"
                style={{
                  width: 64,      // 增大 Logo 尺寸，更醒目
                  height: 64,
                  marginRight: 16, // 增加与文字的间距
                  objectFit: 'contain'
                }}
              />
            </div>

            {/* 🌟 修改点：加大、加粗、艺术字效果 */}
            <Title
              level={3}
              style={{
                marginBottom: 4,
                fontSize: '36px',       // 字体加大到 36px
                fontWeight: 900,        // 加粗到 900
                letterSpacing: '2px',   // 字间距稍微拉开，更活泼
                // 卡通风格的渐变色艺术字
                backgroundImage: 'linear-gradient(135deg, #FF6B6B 0%, #4ECDC4 50%, #45B7D1 100%)',
                WebkitBackgroundClip: 'text',
                WebkitTextFillColor: 'transparent',
                color: '#FF6B6B'        // 后备纯色，兼容旧浏览器
              }}
            >
              招生线索管理系统
            </Title>

            <Text type="secondary">K12 培训机构 · 公海抢单与跟进</Text>
          </div>

          <Form layout="vertical" onFinish={onFinish} size="large">
            <Form.Item
              name="email"
              rules={[{ required: true, message: '请输入邮箱' }]}
            >
              <Input prefix={<UserOutlined />} placeholder="邮箱" />
            </Form.Item>

            <Form.Item
              name="password"
              rules={[{ required: true, message: '请输入密码' }]}
            >
              <Input.Password prefix={<LockOutlined />} placeholder="密码" />
            </Form.Item>

            <Form.Item>
              <Button type="primary" htmlType="submit" loading={loading} block>
                登录
              </Button>
            </Form.Item>

            <Form.Item>
              <Button
                type="default"
                icon={<UserAddOutlined />}
                block
                onClick={() => setRegisterOpen(true)}
              >
                创建账号
              </Button>
            </Form.Item>
          </Form>

          <div
            style={{
              background: '#f6f8fa',
              padding: 12,
              borderRadius: 6,
              fontSize: 12,
            }}
          >
            <Text type="secondary" strong>
              预置测试账号：
            </Text>
            <br />
            <Text type="secondary">
              主管：manager@test.com / manager123
            </Text>
            <br />
            <Text type="secondary">
              销售：sales1@test.com / sales123
            </Text>
            <br />
            <Text type="secondary">
              销售：sales2@test.com / sales123
            </Text>
            <br />
            <Text type="secondary">
              销售：sales3@test.com / sales123
            </Text>
          </div>
        </Space>
      </Card>

      {/* 注册弹窗 */}
      <Modal
        title="创建销售账号"
        open={registerOpen}
        onCancel={() => { setRegisterOpen(false); registerForm.resetFields() }}
        footer={null}
        width={400}
        destroyOnClose
      >
        <div style={{ marginBottom: 16 }}>
          <Text type="secondary">
            创建后需要主管审批通过后才能登录，请填写真实姓名以便主管识别。
          </Text>
        </div>
        <Form
          form={registerForm}
          layout="vertical"
          onFinish={handleRegister}
          size="large"
        >
          <Form.Item
            name="name"
            label="姓名"
            rules={[{ required: true, message: '请输入姓名' }]}
          >
            <Input prefix={<UserOutlined />} placeholder="请输入您的姓名" />
          </Form.Item>

          <Form.Item
            name="email"
            label="邮箱"
            rules={[
              { required: true, message: '请输入邮箱' },
              { type: 'email', message: '请输入有效的邮箱格式' },
            ]}
          >
            <Input placeholder="请输入登录邮箱" />
          </Form.Item>

          <Form.Item
            name="password"
            label="密码"
            rules={[
              { required: true, message: '请输入密码' },
              { min: 6, message: '密码至少6位' },
            ]}
          >
            <Input.Password prefix={<LockOutlined />} placeholder="请设置登录密码（至少6位）" />
          </Form.Item>

          <Form.Item style={{ marginBottom: 0 }}>
            <Button type="primary" htmlType="submit" loading={registerLoading} block>
              提交申请
            </Button>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
