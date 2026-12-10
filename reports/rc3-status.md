# RC3 第一阶段实施报告
基线 RC2 + SDD R3。新增类型化事实修订、连接器/实体映射/运行记录关系表、BINARY(16) UUIDv7、复合 scope 外键、迁移0002、字段映射、质量门禁、固定源同步、定时调度、归档校验重放 API。保留旧接口。

实际执行：pytest -q 12 passed；SQLite 新库 alembic upgrade head 成功；FastAPI import 34 routes；compileall 成功。无 Docker，MySQL/MinIO/Redis/Celery/前端构建与 RC2 真实库升级均未执行。

未完成：旧用户/任务/报告/审批等关系模型与 UUID 转换；事实读取切换、完整血缘与快照；源端增量游标、删除标记、历史值回退及撤销后重新发布的幂等语义；同步短事务租约、分页恢复、枚举映射、连接测试、配置页面、装修 ERP 真实契约。同步当前持有 scope 锁，失败运行记录仅在事务成功时持久化；重放使用当前映射，非历史精确复算。固定 mock 数据源仅供测试，不应接入真实租户。AT01–AT33 未整体执行，不得认定第一阶段验收完成。
