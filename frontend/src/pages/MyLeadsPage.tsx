import { useState, useEffect, useCallback } from 'react'
import {
  Table, Card, Button, Select, Tag, message, Modal, Form, Input,
  DatePicker, Space, Typography,
} from 'antd'
import {
  PhoneOutlined, WechatOutlined, ShopOutlined,
  ReloadOutlined, PlusOutlined, RollbackOutlined,
} from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import {
  getMyLeads, followUpLead, releaseLead,
  ApiException, type LeadOut, type FollowUpOut,
} from '../api/client'

const { Text } = Typography
const { TextArea } = Input

const STATUS_COLORS: Record<string, string> = {
  POOL: 'blue', NEW: 'cyan', FOLLOWING: 'orange', WON: 'green', LOST: 'red',
}
const STATUS_LABELS: Record<string, string> = {
  POOL: '公海', NEW: '待跟进', FOLLOWING: '跟进中', WON: '已成单', LOST: '已流失',
}

function uuidv4() { return crypto.randomUUID() }

export default function MyLeadsPage() {
  const [leads, setLeads] = useState<LeadOut[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(20)
  const [loading, setLoading] = useState(false)
  const [statusFilter, setStatusFilter] = useState<string | undefined>()
  const [followUpOpen, setFollowUpOpen] = useState(false)
  const [selectedLead, setSelectedLead] = useState<LeadOut | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [form] = Form.useForm()

  const fetchLeads = useCallback(async () => {
    setLoading(true)
    try {
      const res = await getMyLeads({ page, size, status: statusFilter })
      setLeads(res.items)
      setTotal(res.total)
    } catch (err) {
      if (err instanceof ApiException) message.error(err.message)
    } finally {
      setLoading(false)
    }
  }, [page, size, statusFilter])

  useEffect(() => { fetchLeads() }, [fetchLeads])

  const openFollowUp = (lead: LeadOut) => {
    setSelectedLead(lead)
    form.resetFields()
    // Default: push to FOLLOWING if NEW, otherwise stay
    const defaultStatus =
      lead.status === 'NEW' || lead.status === 'FOLLOWING'
        ? lead.status === 'NEW' ? 'FOLLOWING' : 'FOLLOWING'
        : undefined
    form.setFieldsValue({ new_status: defaultStatus })
    setFollowUpOpen(true)
  }

  const handleFollowUp = async () => {
    if (!selectedLead) return
    try {
      const values = await form.validateFields()
      setSubmitting(true)
      const body: any = {
        method: values.method,
        content: values.content,
      }
      if (values.next_followup_at) {
        body.next_followup_at = values.next_followup_at.toISOString()
      }
      if (values.new_status) {
        body.new_status = values.new_status
      }
      await followUpLead(selectedLead.id, body, uuidv4())
      message.success('跟进记录已保存')
      setFollowUpOpen(false)
      fetchLeads()
    } catch (err) {
      if (err instanceof ApiException) message.error(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  const handleRelease = async (leadId: string) => {
    Modal.confirm({
      title: '确认放回公海？',
      content: '放回后该线索将出现在公海池中，其他销售可以抢单。',
      onOk: async () => {
        try {
          await releaseLead(leadId)
          message.success('已放回公海')
          fetchLeads()
        } catch (err) {
          if (err instanceof ApiException) message.error(err.message)
        }
      },
    })
  }

  const canFollowUp = (status: string) =>
    status === 'NEW' || status === 'FOLLOWING'

  const columns: ColumnsType<LeadOut> = [
    { title: '家长姓名', dataIndex: 'parent_name', width: 100 },
    { title: '手机号', dataIndex: 'phone', width: 130, render: (v: string) => <Text code>{v}</Text> },
    { title: '孩子年级', dataIndex: 'child_grade', width: 110 },
    { title: '来源', dataIndex: 'source', width: 80, render: (v: string) => <Tag>{v}</Tag> },
    {
      title: '意向', dataIndex: 'intention_level', width: 70,
      render: (v: string) => (
        <Tag color={v === '高' ? 'red' : v === '中' ? 'orange' : 'default'}>{v}</Tag>
      ),
    },
    {
      title: '状态', dataIndex: 'status', width: 80,
      render: (v: string) => <Tag color={STATUS_COLORS[v]}>{STATUS_LABELS[v]}</Tag>,
    },
    {
      title: '最后跟进', dataIndex: 'last_followup_at', width: 160,
      render: (v: string | null) => v ? new Date(v).toLocaleString('zh-CN') : '未跟进',
    },
    {
      title: '操作', key: 'action', width: 200, fixed: 'right',
      render: (_, record) => (
        <Space>
          {canFollowUp(record.status) && (
            <Button type="primary" size="small" icon={<PlusOutlined />}
              onClick={() => openFollowUp(record)}>
              跟进
            </Button>
          )}
          <Button size="small" icon={<RollbackOutlined />}
            onClick={() => handleRelease(record.id)}>
            放回
          </Button>
        </Space>
      ),
    },
  ]

  return (
    <>
      <Card
        title="📋 我的线索"
        extra={
          <Button icon={<ReloadOutlined />} onClick={fetchLeads}>刷新</Button>
        }
      >
        <Space style={{ marginBottom: 16 }}>
          <Select
            placeholder="按状态筛选"
            allowClear
            style={{ width: 130 }}
            value={statusFilter}
            onChange={(v) => { setStatusFilter(v); setPage(1) }}
            options={[
              { value: 'NEW', label: '待跟进' },
              { value: 'FOLLOWING', label: '跟进中' },
              { value: 'WON', label: '已成单(终态)' },
              { value: 'LOST', label: '已流失(终态)' },
            ]}
          />
        </Space>

        <Table
          columns={columns}
          dataSource={leads}
          rowKey="id"
          loading={loading}
          scroll={{ x: 1000 }}
          pagination={{
            current: page, pageSize: size, total, showSizeChanger: true,
            showTotal: (t) => `共 ${t} 条`,
            onChange: (p, s) => { setPage(p); setSize(s) },
          }}
        />
      </Card>

      {/* Follow-up Modal */}
      <Modal
        title={`跟进线索：${selectedLead?.parent_name}`}
        open={followUpOpen}
        onOk={handleFollowUp}
        onCancel={() => setFollowUpOpen(false)}
        confirmLoading={submitting}
        okText="提交跟进"
        cancelText="取消"
        width={600}
      >
        <Form form={form} layout="vertical">
          <Form.Item
            name="method"
            label="跟进方式"
            rules={[{ required: true, message: '请选择跟进方式' }]}
          >
            <Select
              options={[
                { value: '电话', label: '📞 电话' },
                { value: '微信', label: '💬 微信' },
                { value: '到店', label: '🏪 到店' },
              ]}
            />
          </Form.Item>

          <Form.Item
            name="content"
            label="跟进内容"
            rules={[{ required: true, message: '请输入跟进内容' }]}
          >
            <TextArea rows={4} placeholder="记录本次跟进详情..." maxLength={5000} showCount />
          </Form.Item>

          <Form.Item name="next_followup_at" label="下次跟进时间">
            <DatePicker showTime style={{ width: '100%' }} placeholder="选填" />
          </Form.Item>

          <Form.Item name="new_status" label="推进状态">
            <Select
              options={[
                { value: 'FOLLOWING', label: '跟进中' },
                { value: 'WON', label: '✅ 标记成单（终态）' },
                { value: 'LOST', label: '❌ 标记无效/流失（终态）' },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>
    </>
  )
}
