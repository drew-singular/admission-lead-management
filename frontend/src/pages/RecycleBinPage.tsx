import { useState, useEffect, useCallback } from 'react'
import {
  Table, Card, Button, Tag, message, Typography, Space, Modal, Empty,
} from 'antd'
import { UndoOutlined, ReloadOutlined } from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import {
  getRecycleBin,
  restoreLead,
  ApiException,
  type RecycleBinItem,
} from '../api/client'

const { Text } = Typography

export default function RecycleBinPage() {
  const [items, setItems] = useState<RecycleBinItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(20)
  const [loading, setLoading] = useState(false)
  const [restoringId, setRestoringId] = useState<string | null>(null)

  const fetchItems = useCallback(async () => {
    setLoading(true)
    try {
      const res = await getRecycleBin({ page, size })
      setItems(res.items)
      setTotal(res.total)
    } catch (err) {
      if (err instanceof ApiException) message.error(err.message)
    } finally {
      setLoading(false)
    }
  }, [page, size])

  useEffect(() => {
    fetchItems()
  }, [fetchItems])

  const handleRestore = async (leadId: string, parentName: string) => {
    Modal.confirm({
      title: '确认恢复',
      content: `确定要恢复「${parentName}」吗？恢复后该线索将回到原来的位置。`,
      okText: '确认恢复',
      cancelText: '取消',
      onOk: async () => {
        setRestoringId(leadId)
        try {
          const res = await restoreLead(leadId)
          message.success(res.message)
          fetchItems()
        } catch (err) {
          if (err instanceof ApiException) message.error(err.message)
        } finally {
          setRestoringId(null)
        }
      },
    })
  }

  const columns: ColumnsType<RecycleBinItem> = [
    { title: '家长姓名', dataIndex: 'parent_name', key: 'name', width: 100 },
    {
      title: '手机号', dataIndex: 'phone', key: 'phone', width: 130,
      render: (v: string) => <Text code>{v}</Text>,
    },
    { title: '孩子年级', dataIndex: 'child_grade', key: 'grade', width: 110 },
    {
      title: '来源渠道', dataIndex: 'source', key: 'source', width: 90,
      render: (v: string | null) => v ? <Tag>{v}</Tag> : '-',
    },
    {
      title: '删除前状态', dataIndex: 'status', key: 'status', width: 90,
      render: (v: string | null) => {
        if (!v) return '-'
        const labels: Record<string, string> = { POOL: '公海', NEW: '待跟进', FOLLOWING: '跟进中', WON: '已成单', LOST: '已流失' }
        return <Tag>{labels[v] || v}</Tag>
      },
    },
    {
      title: '原持有人', dataIndex: 'owner_name', key: 'owner', width: 100,
      render: (v: string | null) => v || '无',
    },
    {
      title: '删除时间', dataIndex: 'deleted_at', key: 'deleted_at', width: 160,
      render: (v: string) => v ? new Date(v).toLocaleString('zh-CN') : '-',
    },
    {
      title: '剩余天数', dataIndex: 'days_left', key: 'days_left', width: 90,
      render: (v: number) => (
        <Tag color={v <= 1 ? 'red' : v <= 3 ? 'orange' : 'blue'}>
          {v} 天
        </Tag>
      ),
    },
    {
      title: '操作', key: 'action', width: 100, fixed: 'right',
      render: (_, record) => (
        <Button
          type="primary"
          size="small"
          icon={<UndoOutlined />}
          loading={restoringId === record.id}
          onClick={() => handleRestore(record.id, record.parent_name)}
        >
          恢复
        </Button>
      ),
    },
  ]

  return (
    <Card
      title="🗑️ 回收站"
      extra={
        <Space>
          <Text type="secondary">已删除线索保留7天后自动清除</Text>
          <Button icon={<ReloadOutlined />} onClick={fetchItems}>刷新</Button>
        </Space>
      }
    >
      {items.length > 0 ? (
        <Table
          columns={columns}
          dataSource={items}
          rowKey="id"
          loading={loading}
          scroll={{ x: 1000 }}
          pagination={{
            current: page,
            pageSize: size,
            total,
            showSizeChanger: true,
            showTotal: (t) => `共 ${t} 条`,
            onChange: (p, s) => { setPage(p); setSize(s) },
          }}
        />
      ) : (
        <Empty description="回收站为空" />
      )}
    </Card>
  )
}
