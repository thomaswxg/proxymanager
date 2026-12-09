# 本地运行手册

## 启动

```powershell
# 后端
cd backend
$env:PYTHONPATH="."
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 前端
cd frontend
npm run dev
```

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 前端 401 后跳登录 | token 过期，重新登录 |
| 刷新订阅提示 SSRF_BLOCKED | 订阅域名解析到私网；本机调试可设置 `FETCH_ALLOW_PRIVATE_HOSTS=true` |
| 面板测试 DNS 失败 | 检查后端机器到面板域名的解析与出站防火墙 |
| 同步失败但本地数据仍在 | 设计如此：同步失败不会删除本地记录 |
| SQLite 时间比较异常 | 已通过 `ensure_utc` 归一化；如自建脚本请复用该函数 |

## 重置本地数据库

```powershell
Remove-Item backend\proxymanager.db
# 重新启动后端会自动建表并写入种子数据
```

## 生产部署

```bash
cp .env.example .env
# 修改 SECRET_KEY / ENCRYPTION_KEY / POSTGRES_PASSWORD
docker compose -f deploy/compose.yaml up -d --build
```

上线前检查：HTTPS、数据库备份、出站白名单、默认密码替换、日志脱敏、支付渠道验签。
