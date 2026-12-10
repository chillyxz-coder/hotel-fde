# V0.1.0-alpha.6 development increment (not stage-one sign-off)

Baseline RC5 and SDD R5. Actual local pytest: 20 passed (18 regression + 2 new). Fresh SQLite Alembic upgrade and compileall passed. Docker unavailable. No real MySQL/MinIO/Celery/frontend integration or populated RC5 migration tested.

| Work | Status | Evidence / limitation |
|---|---|---|
| WP1 | open | RC5 JSON authority remains |
| WP2 publication | partial | canonical binding, overlay, tombstones; stream precedence over full batches, not unified typed revisions; only daily_rooms mock feed |
| WP2 scheduling | partial | MySQL outbox reader class only; not wired to scheduler/API; RC5 cursor rollback retained |
| WP3 reconciliation | partial | rooms/channel totals and difference records on stream publication; no generic rules or resolution UI |
| WP3 replay | partial | event digest and historical field mapping replay; no new MinIO integration or mapping version API |
| WP4 | partial | local PMS/ERP fixture tests; no container fault injection |
| AG1 | partial | Manifest/ModelPort/ToolPort/Registry; no full R5 SDK or runtime plugin wiring |
| governance | partial | embedded R5 and this trace matrix; R5 acceptance not executed |
| comments | partial | transaction, cursor and plugin boundary comments |

AT01–AT59 are not claimed passed. Do not deploy as production or close phase one.
