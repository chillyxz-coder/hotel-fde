# RC5 implementation status
- WP1: transactional relational identity projection, binary UUIDv7 and scope FK, backfill migration 0005. Legacy aggregate JSON remains authoritative; not a full relational conversion. Approval normalization and multi-scope authorization remain.
- WP2: separate append-only stream engine with contiguous source sequence, atomic page/checkpoint, separate publication cursor, explicit deletion. Manual pull only; legacy hotel metrics do not consume streams. No production MySQL cursor adapter or scheduled stream retry.
- WP3: required/nonnegative/enum rules, field lineage, immutable raw and canonical event payload, mapping version. No full reconciliation, mapping update API or MinIO stream archival/replay.
- WP4: separate mock ERP and PMS event endpoints, shared HTTPFeed, tests and HTTP acceptance script. Docker not available; script not executed.
- Actual tests: 18 passed; SQLite fresh migration and compileall succeeded. No MySQL or Docker validation.
