import { useState, useEffect, useCallback } from 'react'
import {
  Table, Card, Button, Select, Space, Tag, message, Typography, Row, Col, Modal,
} from 'antd'
import { ThunderboltOutlined, ReloadOutlined, DeleteOutlined } from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import { useAuth } from '../contexts/AuthContext'
import {
  getPoolLeads,
  claimLead,
  deleteLead,
  ApiException,
  type LeadOut,
} from '../api/client'

const { Text } = Typography

const STATUS_COLORS: Record<string, string> = {
  POOL: 'blue',
  NEW: 'cyan',
  FOLLOWING: 'orange',
  WON: 'green',
  LOST: 'red',
}

const STATUS_LABELS: Record<string, string> = {
  POOL: '公海',
  NEW: '待跟进',
  FOLLOWING: '跟进中',
  WON: '已成单',
  LOST: '已流失',
}

function uuidv4(): string {
  return crypto.randomUUID()
}

export default function PoolPage() {
  const { user } = useAuth()
  const [leads, setLeads] = useState<LeadOut[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(20)
  const [loading, setLoading] = useState(false)
  const [claimingId, setClaimingId] = useState<string | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)

  // Filters
  const [sourceFilter, setSourceFilter] = useState<string | undefined>()
  const [gradeFilter, setGradeFilter] = useState<string | undefined>()
  const [intentionFilter, setIntentionFilter] = useState<string | undefined>()

  const fetchLeads = useCallback(async () => {
    setLoading(true)
    try {
      const res = await getPoolLeads({
        page,
        size,
        source: sourceFilter,
        child_grade: gradeFilter,
        intention_level: intentionFilter,
      })
      setLeads(res.items)
      setTotal(res.total)
    } catch (err) {
      if (err instanceof ApiException) message.error(err.message)
    } finally {
      setLoading(false)
    }
  }, [page, size, sourceFilter, gradeFilter, intentionFilter])

  useEffect(() => {
    fetchLeads()
  }, [fetchLeads])

  const handleClaim = async (leadId: string) => {
    setClaimingId(leadId)
    try {
      const idemKey = uuidv4()
      const result = await claimLead(leadId, idemKey)
      if (result.success) {
        message.success(`抢单成功！线索「${result.lead?.parent_name}」已归您名下`)
        fetchLeads()
      } else {
        message.info(result.message)
      }
    } catch (err) {
      if (err instanceof ApiException) {
        message.error(err.message)
      }
    } finally {
      setClaimingId(null)
    }
  }

  const handleDelete = async (leadId: string, parentName: string) => {
    Modal.confirm({
      title: '确认删除',
      content: `确定要删除「${parentName}」的信息吗？删除后该线索将移入回收站，7天内可恢复。所有销售将收到通知。`,
      okText: '确认删除',
      cancelText: '取消',
      okButtonProps: { danger: true },
      onOk: async () => {
        setDeletingId(leadId)
        try {
          const res = await deleteLead(leadId)
          message.success(res.message)
          fetchLeads()
        } catch (err) {
          if (err instanceof ApiException) message.error(err.message)
        } finally {
          setDeletingId(null)
        }
      },
    })
  }

  const columns: ColumnsType<LeadOut> = [
    {
      title: '家长姓名',
      dataIndex: 'parent_name',
      width: 100,
    },
    {
      title: '手机号',
      dataIndex: 'phone',
      width: 130,
      render: (v: string) => <Text code>{v}</Text>,
    },
    {
      title: '孩子年级',
      dataIndex: 'child_grade',
      width: 110,
    },
    {
      title: '来源渠道',
      dataIndex: 'source',
      width: 90,
      render: (v: string) => <Tag>{v}</Tag>,
    },
    {
      title: '意向等级',
      dataIndex: 'intention_level',
      width: 90,
      render: (v: string) => (
        <Tag color={v === '高' ? 'red' : v === '中' ? 'orange' : 'default'}>
          {v}
        </Tag>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 80,
      render: (v: string) => (
        <Tag color={STATUS_COLORS[v] || 'default'}>
          {STATUS_LABELS[v] || v}
        </Tag>
      ),
    },
    {
      title: '进入公海时间',
      dataIndex: 'entered_pool_at',
      width: 160,
      render: (v: string | null) => v ? new Date(v).toLocaleString('zh-CN') : '-',
    },
    {
      title: '操作',
      key: 'action',
      width: user?.role === 'manager' ? 180 : 100,
      fixed: 'right',
      render: (_, record) => (
        <Space>
          <Button
            type="primary"
            size="small"
            icon={<ThunderboltOutlined />}
            loading={claimingId === record.id}
            onClick={() => handleClaim(record.id)}
          >
            抢单
          </Button>
          {user?.role === 'manager' && (
            <Button
              danger
              size="small"
              icon={<DeleteOutlined />}
              loading={deletingId === record.id}
              onClick={() => handleDelete(record.id, record.parent_name)}
            >
              删除
            </Button>
          )}
        </Space>
      ),
    },
  ]

  return (
    <Card
      title="🌊 公海线索池"
      extra={
        <Button icon={<ReloadOutlined />} onClick={fetchLeads}>
          刷新
        </Button>
      }
    >
      {/* Filters */}
      <Row gutter={12} style={{ marginBottom: 16 }}>
        <Col>
          <Select
            placeholder="来源渠道"
            allowClear
            style={{ width: 130 }}
            value={sourceFilter}
            onChange={(v) => { setSourceFilter(v); setPage(1) }}
            options={[
              { value: '微信', label: '微信' },
              { value: '抖音', label: '抖音' },
              { value: '转介绍', label: '转介绍' },
              { value: '百度', label: '百度' },
              { value: '线下活动', label: '线下活动' },
              { value: '其他', label: '其他' },
            ]}
          />
        </Col>
        <Col>
          <Select
            placeholder="孩子年级"
            allowClear
            style={{ width: 130 }}
            value={gradeFilter}
            onChange={(v) => { setGradeFilter(v); setPage(1) }}
            options={[
              { value: '小学一年级', label: '小学一年级' },
              { value: '小学二年级', label: '小学二年级' },
              { value: '小学三年级', label: '小学三年级' },
              { value: '小学四年级', label: '小学四年级' },
              { value: '小学五年级', label: '小学五年级' },
              { value: '小学六年级', label: '小学六年级' },
              { value: '初中一年级', label: '初中一年级' },
              { value: '初中二年级', label: '初中二年级' },
              { value: '初中三年级', label: '初中三年级' },
              { value: '高中一年级', label: '高中一年级' },
              { value: '高中二年级', label: '高中二年级' },
              { value: '高中三年级', label: '高中三年级' },
            ]}
          />
        </Col>
        <Col>
          <Select
            placeholder="意向等级"
            allowClear
            style={{ width: 110 }}
            value={intentionFilter}
            onChange={(v) => { setIntentionFilter(v); setPage(1) }}
            options={[
              { value: '高', label: '高' },
              { value: '中', label: '中' },
              { value: '低', label: '低' },
            ]}
          />
        </Col>
      </Row>

      <Table
        columns={columns}
        dataSource={leads}
        rowKey="id"
        loading={loading}
        scroll={{ x: 900 }}
        pagination={{
          current: page,
          pageSize: size,
          total,
          showSizeChanger: true,
          showTotal: (t) => `共 ${t} 条线索`,
          onChange: (p, s) => { setPage(p); setSize(s) },
        }}
      />
    </Card>
  )
}
