# 酒店智能经营工作台 V0.1.0 开发预览

基于 SDD R2 的首批可运行源码候选，不是完整 R2 验收版本。仅用于本地模拟环境，不接真实企业数据。默认账户和密钥不适用于生产。Docker 未在交付环境运行验证。

## 启动
```bash
cp .env.example .env
docker compose up -d --build
docker compose ps
```
浏览器 http://localhost:8080 。默认仅绑定本机；远程部署请使用 SSH 端口转发。finance/admin/manager/other 的初始密码均为 .env 的 DEMO_PASSWORD。finance 导入和确认，manager 创建改善任务，admin 审批，other 用于隔离测试。修改密码环境变量不会更新已有账号。初次启动自动创建表（尚无 Alembic）。

## 操作
finance 登录，依次选择 daily_rooms、channel_daily、expenses，点击同步模拟系统、确认批次。查询 2026-11-01 至 2026-11-30 指标；创建分析，轮询任务，复制 report_id 到资源编号查看报告。API 文档通过容器内 8000/docs 或临时本地端口转发访问。改善任务 API 见 app/main.py，尚无对应完整 UI。

## 测试
```bash
PYTHONPATH=. pytest -q tests/test_core.py
python scripts/acceptance.py
```
第二条需要 Compose 已启动及本机 httpx。验收脚本为冒烟测试，不覆盖全部23项 SDD 验收。当前实际执行核心单测 5 项通过。

## 已知差距
- 通用记录表 JSON 存储、字符串 UUIDv7、自动建表是临时实现，未达到 SDD 的关系模型、BINARY(16)、复合外键及 Alembic 规范。
- 文件导入、固定 REST 分页、固定只读 MySQL 视图、人工确认/撤销、指标、利润桥接、分析快照、基础权限及改善状态机已编码。缺少通用连接器配置、映射、增量检查点、定时同步、原始对象存档、MinIO、错误行下载、完整数据血缘。
- 分析采用 Celery 与 DB 轮询分发、行锁和 LangGraph 单节点确定性计算；未实现正式 outbox、租约、取消、失败恢复策略、LLM 适配、证据校验及异常检测。并发导入幂等及不同批次并发发布尚未保证。
- 改善评价仅保存人工输入及观察限制，不自动计算基线；无完整审批快照、参数修订、角色管理、审计导出、目标中心、工具策略。未实现区域经理、多门店授权。
- 前端为基础操作页，未完成驾驶舱、异常、改善任务及集成配置页面。装修仅 EAC 插件单测。没有真实厂商接入。
- 未完成压测、备份恢复、安全审查、Compose 构建与全链路测试。不要用于生产。详见 openspec/ 原始规范，未修改验收状态。

## V0.1.0 工程候选版升级说明
本包是 dev 的增量工程候选版，不是已通过正式验收的版本。详见 `reports/implementation-status.md`。首次启动 Compose 会执行 Alembic 迁移；旧环境先备份 MySQL，再在测试环境验证迁移。旧 records 表保留，不应继续写入。新增异常查询 GET /api/v1/hotels/{h}/anomalies?start=YYYY-MM-DD&end=YYYY-MM-DD，取消 POST /api/v1/analyses/{id}/cancel，改善列表 GET /api/v1/actions。当前异常仅覆盖收入，不持久化复核。

## RC2 增量升级
先备份 MySQL 和对象存储，保留原 Compose 项目名与 .env，替换源码后执行 `docker compose up -d --build`。新增 MinIO 数据卷及环境变量（见 .env.example），请设置独立强密码。未配置 MINIO_ENDPOINT 时本地开发不归档。RC2 无新增数据库迁移版本，沿用 0001。详见 reports/rc2-status.md。

## RC3 / SDD R3 第一阶段增量
先备份 RC2 MySQL 与 MinIO，保留 Compose 项目名和 .env，停止旧服务后执行 `docker compose up -d --build`。迁移 0002 新增 integration_* 表并回填已确认/撤销批次的类型化事实。禁止直接降级，失败时恢复备份。新增 integration-scheduler 服务。

管理员使用原登录接口取得 token，POST `/api/v1/integration/connectors`，例如：
```json
{"name":"pms-rooms","source":"rest","dataset":"daily_rooms","mapping":{"business_date":"business_date","sellable_rooms":"sellable_rooms","sold_rooms":"sold_rooms","room_revenue":"room_revenue"},"interval_seconds":0}
```
GET `/api/v1/integration/connectors` 查询；POST `/api/v1/integration/connectors/{id}/run` 同步；返回 batch_id 后沿用原确认接口。PUT `/api/v1/integration/connectors/{id}/mapping` 提交 mapping 与 expected_version；POST `/api/v1/integration/connectors/{id}/entities` 提交 external_id；GET `/api/v1/integration/runs` 查询；POST `/api/v1/integration/runs/{id}/replay` 按当前映射重放已归档数据。所有请求需 Bearer token。interval_seconds=0 手动，60–86400 定时。

当前为开发候选版，固定模拟数据源，非通用厂商连接器。增量为全量拉取后按业务键比较，不是源端游标增量。经营事实读取已切换至类型化事实表，批次状态仍由旧聚合表控制，尚未完成全量关系模型切换。详见 reports/rc4-status.md。

## RC5 增量工程
新增 `/api/v1/streams`：POST 创建，POST `/{id}/pull` 拉取一页，POST `/{id}/publish`（through 整数）确认发布，GET `/{id}` 查看事实及血缘。独立于旧酒店指标读取链路。启动 Compose 后运行 `python scripts/acceptance_rc5.py`（需 httpx）。详见 reports/rc5-status.md；尚未关闭第一阶段。

## V0.1.0-alpha.6 (partial development increment)
See `reports/alpha6-status.md` for actual test results and open work. Back up database before `docker compose run --rm migrate`. New migration 0006 creates stream bindings and reconciliation differences. To try the canonical feed, create a stream with source `hotel_canonical`, identity mapping for business_date, sellable_rooms, sold_rooms, room_revenue; POST `/api/v1/streams/{id}/bind` with `{"dataset":"daily_rooms"}` before publishing. Pull and publish each of three events; the hotel metrics read path sees 80 rooms, 90 rooms, then deletion. Channel data must reconcile before profit can be trusted. Bound stream events override matching full-import keys, even later imports; this is a temporary explicit precedence rule. No production sign-off.
