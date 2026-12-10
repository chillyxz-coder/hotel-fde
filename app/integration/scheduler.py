import time,logging
from datetime import datetime
from sqlalchemy import select
from app.store import Session
from app.integration.models import Connector
from app.integration.service import execute_sync
from app.main import lock_scope,stage

def tick():
    with Session() as s:
        ids=list(s.execute(select(Connector.id,Connector.tenant,Connector.scope).where(Connector.enabled==True,Connector.next_run<=datetime.utcnow()).limit(50)))
    for id,tenant,scope in ids:
        u={'tenant':tenant,'scope':scope,'sub':'integration-scheduler','role':'admin'}
        try: execute_sync(id,u,stage)
        except Exception: logging.exception('sync failed')
if __name__=='__main__':
    while True:
        try: tick()
        except Exception: logging.exception('integration scheduler failed')
        time.sleep(10)
