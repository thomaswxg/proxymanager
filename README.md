# ProxyManager

代理订阅与节点管理平台。按《ProxyManager 完整开发实施手册 V2.0》实现：

- **阶段 0** 工程骨架：FastAPI + SQLAlchemy + Alembic + React/TS/Ant Design + Compose + CI
- **阶段 1** 订阅导入：URL/文本订阅、Base64/URI/Clash YAML 解析、节点统一、去重、来源映射、分组、刷新历史
- **阶段 2** 节点增强：Base64 / Clash-Mihomo / sing-box 转换、TCP 延迟探测、自动刷新、订阅令牌
- **阶段 3** 3X-UI 集成：多面板登记、连接测试、只读同步、入站/客户端、流量快照与 counter_epoch
- **阶段 4** 用户与套餐：RBAC、套餐版本快照、用户订阅实例、节点权益、订阅输出、用户门户
- **阶段 5** 订单支付：订单状态机、模拟支付回调验签、幂等交易记录、续费开通

## 快速开始

```powershell
# 1. 后端
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. 前端（另开终端）
cd frontend
npm install
npm run dev

# 3. 启动后端
cd backend
$env:PYTHONPATH="."
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

访问 http://127.0.0.1:5173（Vite 已配置监听 0.0.0.0，`localhost` 与 `127.0.0.1` 均可访问）

默认账号：

| 角色 | 邮箱 | 密码 |
| --- | --- | --- |
| 超级管理员 | `admin@proxymanager.com` | `Admin@123456` |
| 演示用户 | `demo@proxymanager.com` | `Demo@123456` |

> 生产环境必须修改默认密码、`SECRET_KEY`、`ENCRYPTION_KEY`，并启用 HTTPS。

## 使用 PostgreSQL

```powershell
$env:DATABASE_URL="postgresql+psycopg://proxymanager:password@127.0.0.1:5432/proxymanager"
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```

SQLite 模式启动时会自动建表，便于本机快速体验；生产请始终使用 Alembic。

## 目录结构

```
backend/app/
  api/v1/          # 路由层（auth/nodes/panels/billing/conversions/...）
  core/            # 配置、安全、日志、分页、错误
  db/              # session、Base
  models/          # SQLAlchemy ORM
  schemas/         # Pydantic DTO
  services/        # 业务服务（fetcher/sources/jobs/panels/probe/...）
  adapters/
    subscription/  # vless/vmess/trojan/ss/hysteria2/Clash 解析
    converter/     # base64 / Clash / sing-box 输出
    panels/        # 3X-UI 只读适配器
frontend/src/
  api/ components/ layouts/ pages/ router/ stores/ types/
deploy/            # compose、nginx、dev 脚本
```

## 安全基线（已实现）

- 订阅抓取 SSRF 防护：scheme 限制、DNS 解析后私网/环回/元数据地址拦截、逐跳重定向校验、超时与响应体上限
- 订阅 URL、节点凭据、面板凭据、原始 URI 使用 Fernet 加密存储
- 订阅 token 仅保存 SHA-256 哈希，支持吊销、过期与使用时间记录
- JWT 登录、bcrypt 密码哈希、RBAC 角色与管理员接口保护
- 支付回调 HMAC 验签、金额/币种校验、`provider + trade_no` 唯一约束与幂等
- 审计日志覆盖登录、创建、刷新、同步、授权、支付等关键动作
- 3X-UI 默认只读；流量使用 `counter_epoch` 处理计数器重置

## 测试

```powershell
$env:PYTHONPATH="."
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
cd frontend; npm run build
```

## 已知边界

- 真实支付渠道尚未接入，当前提供带 HMAC 验签的模拟 Provider
- 3X-UI 路径与字段以目标版本实测为准；UI 中可查看连接测试的分项结果
- 后台任务为单实例内存执行器，生产建议替换为 Celery/ARQ + Redis
- 前端暂未做代码分包，构建体积提示不影响运行
