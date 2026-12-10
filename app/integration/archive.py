"""Private content-addressed archive; no public bucket or user-controlled endpoint."""
import os,io,hashlib

def archive(tenant,scope,data):
    endpoint=os.getenv('MINIO_ENDPOINT')
    if not endpoint: return None
    from minio import Minio
    c=Minio(endpoint,access_key=os.environ['MINIO_ACCESS_KEY'],secret_key=os.environ['MINIO_SECRET_KEY'],secure=os.getenv('MINIO_SECURE','false')=='true')
    bucket='hotel-raw'; key=hashlib.sha256(f'{tenant}/{scope}'.encode()).hexdigest()+'/'+hashlib.sha256(data).hexdigest()
    if not c.bucket_exists(bucket):
        try: c.make_bucket(bucket)
        except Exception:
            if not c.bucket_exists(bucket): raise
    c.put_object(bucket,key,io.BytesIO(data),len(data),content_type='application/octet-stream')
    return key

def restore(tenant,scope,key,digest):
    expected=hashlib.sha256(f'{tenant}/{scope}'.encode()).hexdigest()+'/'+digest
    if key!=expected: raise ValueError('archive scope mismatch')
    from minio import Minio
    c=Minio(os.environ['MINIO_ENDPOINT'],access_key=os.environ['MINIO_ACCESS_KEY'],secret_key=os.environ['MINIO_SECRET_KEY'],secure=os.getenv('MINIO_SECURE','false')=='true')
    response=c.get_object('hotel-raw',key)
    try: data=response.read(100_000_001)
    finally: response.close(); response.release_conn()
    if len(data)>100_000_000 or hashlib.sha256(data).hexdigest()!=digest: raise ValueError('archive integrity')
    return data
