# 📋 招生线索分配与跟进系统

K12 培训机构招生线索管理系统：公海线索池 → 销售抢单 → SOP 跟进 → 成单/流失。

---

## 技术选型说明

| 层面 | 技术 | 选型理由 |
|------|------|----------|
| **后端框架** | Python 3.12 + FastAPI | 异步性能优秀、自动 OpenAPI 文档、类型安全 |
| **数据库** | PostgreSQL 16 | 成熟的关系型数据库，原生支持 `SELECT FOR UPDATE`、`SKIP LOCKED`、唯一约束，是实现并发安全的核心保障 |
| **ORM** | SQLAlchemy 2.0 (async) | 支持原生 SQL 和 ORM 双模式，async 驱动 (asyncpg) |
| **认证** | JWT (python-jose) | 无状态认证，`Authorization: Bearer <token>` 标准 |
| **密码哈希** | bcrypt (passlib) | 加盐哈希，满足安全要求（数据库中禁止明文） |
| **前端** | React 18 + TypeScript + Ant Design 5 | 中文友好的企业级 UI 组件库 |
| **图表** | @ant-design/charts | 主管看板的柱状图/饼图 |
| **定时任务** | APScheduler | 轻量级进程内调度器，无需额外中间件 |
| **频率限制** | slowapi | 基于用户 JWT 的滑动窗口限频 |
| **容器化** | Docker Compose | 一键启动 db + backend + frontend |
| **压测工具** | k6 (Grafana) | 专业的并发负载测试 |

---

## 抢单并发方案说明

### 选择：PostgreSQL 行锁（`SELECT ... FOR UPDATE SKIP LOCKED`）+ 乐观锁（version 字段）

### 为什么选择这个方案？

1. **行锁 (`FOR UPDATE`)**：在事务中锁定目标行，其他并发事务必须等待或跳过。这是数据库层面最可靠的并发控制手段。

2. **`SKIP LOCKED`**：如果行已被其他事务锁定，立即跳过（返回空结果），避免排队等待造成的响应延迟。配合应用层检测 `None` 返回，快速返回 409 冲突。

3. **乐观锁 (`version` 字段)**：每次更新时 `WHERE version = <old_version>`，`SET version = version + 1`。防止"读-改-写"过程中的 lost-update 问题。即使行锁因某种原因失效，乐观锁也能兜底。

4. **唯一约束（Idempotency-Key 表）**：`idempotency_keys.key` 列有 UNIQUE 约束，确保同一个幂等键只能写入一次。这是幂等性的数据库级保障。

### 抢单流程（核心事务）

```
1. 客户端生成 UUID，放入 Idempotency-Key 请求头
2. BEGIN 事务
3. SELECT * FROM leads WHERE id = ? FOR UPDATE SKIP LOCKED
   ↓
4. 如果返回空 → 检查行是否存在
   ├── 不存在 → 返回 404 LEAD_NOT_FOUND
   └── 存在但被锁 → 返回 409 LEAD_ALREADY_CLAIMED（正在被抢）
   ↓
5. 检查状态是否为 POOL → 否 → 返回 409 LEAD_ALREADY_CLAIMED
6. 检查用户配额是否超限 → 是 → 返回 409 QUOTA_EXCEEDED
7. UPDATE leads SET status='NEW', owner_id=?, version=version+1
   WHERE id=? AND version=?  ← 乐观锁检查
8. INSERT INTO idempotency_keys → 幂等记录
9. COMMIT
```

### 回收与抢单并发安全

回收定时任务同样使用 `SELECT ... FOR UPDATE SKIP LOCKED`。如果一条线索正在被抢单（行被锁定），回收任务会跳过它。两者的并发安全性由 PostgreSQL 的行锁机制保证。

---

## 数据库表结构

### ER 图（文字描述）

```
┌──────────┐       ┌──────────┐       ┌──────────────┐
│   User   │       │   Lead   │       │  FollowUp    │
├──────────┤       ├──────────┤       ├──────────────┤
│ id (PK)  │──┐    │ id (PK)  │──┐    │ id (PK)      │
│ name     │  │    │parent_name│  │    │ lead_id (FK) │──→ Lead
│ email    │  │    │ phone    │  │    │ sales_id(FK) │──→ User
│ role     │  │    │child_grade│  │    │ method       │
│ hashed_pw│  │    │ source   │  │    │ content      │
│quota_lim.│  │    │intention │  │    │next_followup │
│created_at│  │    │ status   │  │    │ created_at   │
└──────────┘  │    │owner(FK) │←─┘    └──────────────┘
              │    │last_fu_at│
              ├───→│pooled_at │
              │    │ version  │  (optimistic lock)
              │    │ is_active│
              │    │created_at│
              │    │updated_at│
              │    └──────────┘
              │
              │    ┌──────────────────┐
              └───→│ IdempotencyKey   │
                   ├──────────────────┤
                   │ id (PK)          │
                   │ key (UNIQUE)     │
                   │ response_status  │
                   │ response_body    │
                   │ user_id (FK)     │→ User
                   │ created_at       │
                   └──────────────────┘
```

### 建表语句（核心字段）

```sql
-- users
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    role user_role NOT NULL,            -- 'sales' or 'manager'
    hashed_password VARCHAR(255) NOT NULL,
    quota_limit INTEGER DEFAULT 50,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- leads
CREATE TABLE leads (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    parent_name VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    child_grade VARCHAR(50) NOT NULL,
    source lead_source NOT NULL,
    intention_level lead_intention NOT NULL,
    status lead_status DEFAULT 'POOL' NOT NULL,
    owner_id UUID REFERENCES users(id) ON DELETE SET NULL,
    last_followup_at TIMESTAMPTZ,
    entered_pool_at TIMESTAMPTZ DEFAULT now(),
    version INTEGER DEFAULT 1,          -- optimistic lock
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX idx_leads_status ON leads(status);
CREATE INDEX idx_leads_owner ON leads(owner_id);

-- follow_ups
CREATE TABLE follow_ups (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    sales_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    method followup_method NOT NULL,
    content TEXT NOT NULL,
    next_followup_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- idempotency_keys
CREATE TABLE idempotency_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    key VARCHAR(255) UNIQUE NOT NULL,
    response_status_code INTEGER NOT NULL,
    response_body TEXT NOT NULL,
    user_id UUID NOT NULL REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX idx_idempotency_key ON idempotency_keys(key);
```

---

## 接口列表

| 方法 | 路径 | 说明 | 鉴权 | 频率限制 |
|------|------|------|------|----------|
| `POST` | `/api/auth/login` | 登录获取 token | 无 | 无 |
| `GET` | `/api/leads/pool` | 公海线索列表（分页+筛选） | 所有角色 | 无 |
| `POST` | `/api/leads/{id}/claim` | 抢单（核心） | 所有角色 | 200次/秒/用户 |
| `GET` | `/api/leads/mine` | 我的线索列表（分页+筛选） | 所有角色 | 无 |
| `POST` | `/api/leads/{id}/follow-up` | 提交跟进记录 | 所有角色 | 200次/秒/用户 |
| `POST` | `/api/leads/{id}/release` | 主动放回公海 | 所有角色 | 无 |
| `GET` | `/api/stats/overview` | 主管看板数据 | manager | 无 |
| `GET` | `/api/health` | 健康检查 | 无 | 无 |

### 统一错误响应格式

```json
{
  "code": "LEAD_ALREADY_CLAIMED",
  "message": "该线索已被他人抢走",
  "trace_id": "abc12345"
}
```

### 错误码列表

| 错误码 | HTTP Status | 说明 |
|--------|-------------|------|
| `UNAUTHORIZED` | 401 | 未登录或 token 过期 |
| `FORBIDDEN` | 403 | 权限不足 |
| `VALIDATION_ERROR` | 400 | 参数验证失败 |
| `ILLEGAL_STATE_TRANSITION` | 400 | 非法的状态流转 |
| `LEAD_ALREADY_CLAIMED` | 409 | 线索已被他人抢走 |
| `QUOTA_EXCEEDED` | 409 | 抢单配额已用完 |
| `LEAD_NOT_FOUND` | 404 | 线索不存在 |
| `NOT_OWNER` | 403 | 不是您的线索 |
| `DUPLICATE_REQUEST` | 200/201 | 幂等命中，返回首次结果 |
| `INTERNAL_ERROR` | 500 | 服务器内部错误 |

### Idempotency-Key

`claim` 和 `follow-up` 端点要求请求头携带 `Idempotency-Key: <uuid>`。相同 key 的重复请求返回首次结果，不产生副作用。

---

## 线索状态机

```
公海(POOL) ──抢单──▶ 待跟进(NEW)
                      │
                 首次跟进
                      │
                      ▼
                  跟进中(FOLLOWING) ──跟进──▶ 跟进中(FOLLOWING)
                      │                           （可多次）
                      ├──标记成单──▶ 已成单(WON) ← 终态
                      ├──标记无效──▶ 已流失(LOST) ← 终态
                      │
                  超时回收/主动放回
                      │
                      ▼
                  公海(POOL)
```

---

## 本地启动步骤

### 前置条件

- [Docker Desktop](https://www.docker.com/products/docker-desktop) 已安装
- [k6](https://grafana.com/docs/k6/latest/get-started/installation/) 已安装（仅压测需要）

### 一键启动

```bash
cd lead-management
docker compose up --build
```

启动后：
- **前端页面**：http://localhost
- **后端 API 文档（Swagger）**：http://localhost:8000/docs
- **健康检查**：http://localhost:8000/api/health

### 预置账号

| 角色 | 邮箱 | 密码 | 抢单配额 |
|------|------|------|----------|
| 主管 | manager@test.com | manager123 | 100 |
| 销售1 | sales1@test.com | sales123 | 50 |
| 销售2 | sales2@test.com | sales123 | 50 |
| 销售3 | sales3@test.com | sales123 | 50 |

数据库自动初始化 20 条公海线索。

### 运行并发压测

```bash
# 确保 docker compose 已启动
k6 run k6-test/claim-test.js
```

**预期结果**：100 个并发请求抢同一条线索，**只有 1 个成功（200）**，其余 99 个返回 409。

压测结果会自动保存到 `k6-test/results.json`。

---

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `DATABASE_URL` | `postgresql+asyncpg://leaduser:leadpass@db:5432/leaddb` | 数据库连接 |
| `SECRET_KEY` | `dev-secret-key...` | JWT 签名密钥（生产必换） |
| `RECYCLE_HOURS` | `24` | 超时回收小时数（测试可调短如 0.1 = 6分钟） |
| `RECYCLE_INTERVAL_MINUTES` | `1` | 定时任务检查间隔 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `480` | JWT 有效期（8小时） |

---

## 生产环境注意事项

1. **HTTPS/TLS**：生产环境必须启用 HTTPS，当前 demo 使用 HTTP
2. **SECRET_KEY**：必须更换为随机生成的强密钥，且不提交到版本控制
3. **Token 不落日志**：当前实现已避免，生产应继续确保 JWT 不输出到日志
4. **频率限制**：当前 `200/second` 为测试值，生产建议调至 `1/second`（抢单）和 `3/second`（跟进）
5. **数据库密码**：使用 Docker secrets 或环境变量注入，不要硬编码
6. **PostgreSQL 连接池**：当前 `pool_size=20`，生产需按负载调优

---

## 已知问题 / 未完成项

1. **Sliding window 频率限制**：当前 slowapi 使用固定窗口，严格意义上不是滑动窗口，但满足基本防刷需求
2. **手机号脱敏**：在 Pydantic schema 层统一脱敏，前端展示的是服务端已脱敏后的数据
3. **分页**：所有列表端点均已支持 `page`/`size` 分页
4. **回收时机**：回收基于 `updated_at`（最后修改时间）而非纯 `last_followup_at`，确保刚被认领暂无跟进记录的线索也能正确回收

---

## AI 协作说明

本项目完全由 Claude Code（Anthropic Claude 4.x）辅助开发。AI 负责：

- 项目整体架构设计
- 全部后端代码（FastAPI、SQLAlchemy、JWT 认证、并发安全）
- 全部前端代码（React、Ant Design、图表）
- Docker Compose 编排
- k6 压测脚本
- 本文档

人工负责需求定义、代码审查和技术方案确认。
