import { useState, useEffect, useCallback } from 'react'
import {
  Card, Row, Col, Statistic, Table, Tag, message, Typography, Button, Modal, Space,
  Empty, Drawer, Collapse, Input, Divider, List,
} from 'antd'
import {
  TeamOutlined, ThunderboltOutlined, UserOutlined,
  InboxOutlined, CheckOutlined, CloseOutlined,
  SendOutlined, EyeOutlined,
} from '@ant-design/icons'
import { Column, Pie } from '@ant-design/charts'
import { useAuth } from '../contexts/AuthContext'
import {
  getStatsOverview, getPendingApprovals, approveUser, rejectUser,
  deleteUser,
  getSalesLeadsDetail, submitSuggestion,
  ApiException,
  type StatsOverview, type SalesStats, type ApprovalUser,
  type SalesDetailResponse,
} from '../api/client'

const { Title, Text } = Typography

const STATUS_COLORS: Record<string, string> = {
  POOL: '#1890ff',
  NEW: '#13c2c2',
  FOLLOWING: '#fa8c16',
  WON: '#52c41a',
  LOST: '#f5222d',
}
const STATUS_LABELS: Record<string, string> = {
  POOL: '公海', NEW: '待跟进', FOLLOWING: '跟进中', WON: '已成单', LOST: '已流失',
}

export default function DashboardPage() {
  const { notifyPendingCountChanged } = useAuth()
  const [stats, setStats] = useState<StatsOverview | null>(null)
  const [loading, setLoading] = useState(false)
  const [approvals, setApprovals] = useState<ApprovalUser[]>([])
  const [approvalsLoading, setApprovalsLoading] = useState(false)
  const [approvingId, setApprovingId] = useState<string | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [salesDetail, setSalesDetail] = useState<SalesDetailResponse | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [suggestion, setSuggestion] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const fetchStats = async () => {
    setLoading(true)
    try {
      const res = await getStatsOverview()
      setStats(res)
    } catch (err) {
      if (err instanceof ApiException) message.error(err.message)
    } finally {
      setLoading(false)
    }
  }

  const fetchApprovals = useCallback(async () => {
    setApprovalsLoading(true)
    try {
      const res = await getPendingApprovals()
      setApprovals(res)
    } catch (err) {
      // Silently ignore — this is a background refresh
    } finally {
      setApprovalsLoading(false)
    }
  }, [])

  useEffect(() => { fetchStats(); fetchApprovals() }, [fetchApprovals])

  const handleApprove = async (userId: string) => {
    setApprovingId(userId)
    try {
      const res = await approveUser(userId)
      message.success(res.message)
      notifyPendingCountChanged()
      fetchApprovals()
    } catch (err) {
      if (err instanceof ApiException) message.error(err.message)
    } finally {
      setApprovingId(null)
    }
  }

  const handleReject = async (userId: string, userName: string) => {
    Modal.confirm({
      title: '确认拒绝',
      content: `确定要拒绝 ${userName} 的账号申请吗？该账号将被删除。`,
      okText: '确认拒绝',
      cancelText: '取消',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          const res = await rejectUser(userId)
          message.success(res.message)
          notifyPendingCountChanged()
          fetchApprovals()
        } catch (err) {
          if (err instanceof ApiException) message.error(err.message)
        }
      },
    })
  }

  const handleDeleteUser = async (userId: string, userName: string) => {
    Modal.confirm({
      title: '确认注销',
      content: `确定要注销销售「${userName}」的账号吗？注销后该销售的所有个人信息将被删除，其名下的线索将回到公海。`,
      okText: '确认注销',
      cancelText: '取消',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          const res = await deleteUser(userId)
          message.success(res.message)
          fetchStats()
        } catch (err) {
          if (err instanceof ApiException) message.error(err.message)
        }
      },
    })
  }

  const openSalesDetail = async (salesId: string) => {
    setDrawerOpen(true)
    setDetailLoading(true)
    setSuggestion('')
    try {
      const res = await getSalesLeadsDetail(salesId)
      setSalesDetail(res)
    } catch (err) {
      if (err instanceof ApiException) message.error(err.message)
    } finally {
      setDetailLoading(false)
    }
  }

  const handleSubmitSuggestion = async () => {
    if (!suggestion.trim() || !salesDetail) return
    setSubmitting(true)
    try {
      const res = await submitSuggestion(salesDetail.sales_id, suggestion.trim())
      message.success(res.message)
      setSuggestion('')
    } catch (err) {
      if (err instanceof ApiException) message.error(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  const approvalColumns = [
    { title: '姓名', dataIndex: 'name', key: 'name' },
    { title: '邮箱', dataIndex: 'email', key: 'email' },
    {
      title: '申请时间', dataIndex: 'created_at', key: 'created_at',
      render: (v: string) => v ? new Date(v).toLocaleString('zh-CN') : '-',
    },
    {
      title: '操作', key: 'action', width: 200,
      render: (_: any, record: ApprovalUser) => (
        <Space>
          <Button
            type="primary"
            size="small"
            icon={<CheckOutlined />}
            loading={approvingId === record.id}
            onClick={() => handleApprove(record.id)}
          >
            同意
          </Button>
          <Button
            danger
            size="small"
            icon={<CloseOutlined />}
            onClick={() => handleReject(record.id, record.name)}
          >
            拒绝
          </Button>
        </Space>
      ),
    },
  ]

  if (!stats) return <Card loading={loading} />

  // Pie chart data: status distribution
  const pieData = Object.entries(stats.status_distribution).map(([status, count]) => ({
    type: STATUS_LABELS[status] || status,
    value: count,
  }))

  // Column chart data: per-sales
  const columnData = stats.sales_stats.flatMap((s: SalesStats) => [
    { sales: s.sales_name, type: '待跟进', value: s.new_count },
    { sales: s.sales_name, type: '跟进中', value: s.following_count },
    { sales: s.sales_name, type: '已成单', value: s.won_count },
    { sales: s.sales_name, type: '已流失', value: s.lost_count },
  ])

  const salesColumns = [
    {
      title: '销售', dataIndex: 'sales_name', key: 'name',
      render: (v: string, record: SalesStats) => (
        <Button
          type="link"
          icon={<EyeOutlined />}
          onClick={() => openSalesDetail(record.sales_id)}
          style={{ padding: 0 }}
        >
          {v}
        </Button>
      ),
    },
    { title: '总线索', dataIndex: 'lead_count', key: 'total' },
    {
      title: '待跟进', dataIndex: 'new_count', key: 'new',
      render: (v: number) => <Tag color="cyan">{v}</Tag>,
    },
    {
      title: '跟进中', dataIndex: 'following_count', key: 'following',
      render: (v: number) => <Tag color="orange">{v}</Tag>,
    },
    {
      title: '已成单', dataIndex: 'won_count', key: 'won',
      render: (v: number) => <Tag color="green">{v}</Tag>,
    },
    {
      title: '已流失', dataIndex: 'lost_count', key: 'lost',
      render: (v: number) => <Tag color="red">{v}</Tag>,
    },
    { title: '今日抢单', dataIndex: 'today_claims', key: 'tclaims' },
    { title: '今日跟进', dataIndex: 'today_followups', key: 'tfollowups' },
    {
      title: '操作', key: 'action', width: 100,
      render: (_: any, record: SalesStats) => (
        <Button
          danger
          size="small"
          onClick={() => handleDeleteUser(record.sales_id, record.sales_name)}
        >
          注销
        </Button>
      ),
    },
  ]

  return (
    <>
      <Title level={4} style={{ marginBottom: 16 }}>📊 主管看板</Title>

      {/* 待审批账号 */}
      <Card
        title={
          <Space>
            <span>📋 待审批账号</span>
            {approvals.length > 0 && (
              <Tag color="red">{approvals.length} 个待处理</Tag>
            )}
          </Space>
        }
        style={{ marginBottom: 24 }}
      >
        {approvals.length > 0 ? (
          <Table
            dataSource={approvals}
            columns={approvalColumns}
            rowKey="id"
            loading={approvalsLoading}
            pagination={false}
            size="small"
          />
        ) : (
          <Empty description="暂无待审批的账号申请" />
        )}
      </Card>

      {/* Summary cards */}
      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col span={6}>
          <Card>
            <Statistic title="总线索数" value={stats.total_leads} prefix={<InboxOutlined />} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="公海线索" value={stats.pool_leads} prefix={<TeamOutlined />} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="今日抢单" value={stats.today_claims} prefix={<ThunderboltOutlined />} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="今日跟进" value={stats.today_followups} prefix={<UserOutlined />} />
          </Card>
        </Col>
      </Row>

      {/* Charts */}
      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col span={12}>
          <Card title="线索状态分布（饼图）">
            <Pie
              data={pieData}
              angleField="value"
              colorField="type"
              radius={0.8}
              label={{
                type: 'outer',
                content: '{name}\n{value}',
              }}
              color={Object.values(STATUS_COLORS)}
              height={300}
            />
          </Card>
        </Col>
        <Col span={12}>
          <Card title="各销售人员线索状态（柱状图）">
            <Column
              data={columnData}
              xField="sales"
              yField="value"
              seriesField="type"
              isGroup
              color={['#13c2c2', '#fa8c16', '#52c41a', '#f5222d']}
              height={300}
            />
          </Card>
        </Col>
      </Row>

      {/* Sales detail table */}
      <Card title="各销售业绩明细">
        <Table
          dataSource={stats.sales_stats}
          columns={salesColumns}
          rowKey="sales_id"
          pagination={false}
        />
      </Card>

      {/* Sales detail Drawer */}
      <Drawer
        title={`📋 ${salesDetail?.sales_name || ''} 的线索详情`}
        placement="right"
        width={640}
        open={drawerOpen}
        onClose={() => { setDrawerOpen(false); setSalesDetail(null) }}
        loading={detailLoading}
      >
        {salesDetail && salesDetail.leads.length > 0 ? (
          <>
            <Collapse
              items={salesDetail.leads.map((lead) => ({
                key: lead.id,
                label: (
                  <Space>
                    <Text strong>{lead.parent_name}</Text>
                    <Text code>{lead.phone}</Text>
                    <Tag>{lead.child_grade}</Tag>
                    <Tag color={STATUS_COLORS[lead.status || ''] || 'default'}>
                      {STATUS_LABELS[lead.status || ''] || lead.status}
                    </Tag>
                  </Space>
                ),
                children: (
                  <>
                    <Row gutter={16} style={{ marginBottom: 12 }}>
                      <Col span={8}><Text type="secondary">来源：</Text>{lead.source || '-'}</Col>
                      <Col span={8}><Text type="secondary">意向：</Text>
                        <Tag color={lead.intention_level === '高' ? 'red' : lead.intention_level === '中' ? 'orange' : 'default'}>
                          {lead.intention_level || '-'}
                        </Tag>
                      </Col>
                    </Row>
                    <Text type="secondary">跟进记录：</Text>
                    {lead.follow_ups.length > 0 ? (
                      <List
                        size="small"
                        dataSource={lead.follow_ups}
                        renderItem={(fu) => (
                          <List.Item style={{ padding: '8px 0' }}>
                            <List.Item.Meta
                              title={
                                <Space>
                                  <Tag>{fu.method}</Tag>
                                  <Text style={{ fontSize: 12, color: '#999' }}>
                                    {new Date(fu.created_at).toLocaleString('zh-CN')}
                                  </Text>
                                </Space>
                              }
                              description={fu.content}
                            />
                          </List.Item>
                        )}
                      />
                    ) : (
                      <Text type="secondary" style={{ display: 'block', marginBottom: 8 }}>暂无跟进记录</Text>
                    )}
                  </>
                ),
              }))}
            />

            <Divider />

            {/* Suggestion input */}
            <Text strong>✍️ 提交跟进建议：</Text>
            <Input.TextArea
              rows={3}
              value={suggestion}
              onChange={(e) => setSuggestion(e.target.value)}
              placeholder="请输入对该销售的跟进建议..."
              style={{ marginTop: 8, marginBottom: 12 }}
            />
            <Button
              type="primary"
              icon={<SendOutlined />}
              loading={submitting}
              onClick={handleSubmitSuggestion}
              disabled={!suggestion.trim()}
              block
            >
              发送建议
            </Button>
          </>
        ) : (
          <Empty description="该销售暂无抢单记录" />
        )}
      </Drawer>
    </>
  )
}
