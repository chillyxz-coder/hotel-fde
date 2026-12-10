from fastapi import FastAPI
app=FastAPI()
@app.get('/events')
def events(after:int=0):
    data=[{'seq':1,'key':'P1','op':'upsert','data':{'contract':200000,'cost':90000}},{'seq':2,'key':'P2','op':'upsert','data':{'contract':100000,'cost':50000}},{'seq':3,'key':'P1','op':'upsert','data':{'contract':200000,'cost':170000}},{'seq':4,'key':'P2','op':'delete'}]
    return {'events':[x for x in data if x['seq']>after][:2]}
