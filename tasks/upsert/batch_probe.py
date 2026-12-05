import json
from sqlite_utils import Database
db=Database(memory=True);t=db.table('items')
t.insert_all(({'id':i,'a':-1,'b':-2} for i in range(200)),pk='id')
assert db.supports_on_conflict
trace=[];db.conn.set_trace_callback(trace.append)
t.upsert_all([{'id':i,'a':i+10} if i<100 else {'id':i,'b':i+20} for i in range(200)],pk='id',batch_size=200)
rows=list(t.rows_where(order_by='id'))
assert all((r['a'],r['b'])==((i+10,-2) if i<100 else (-1,i+20)) for i,r in enumerate(rows))
writes=[s for s in trace if s.lstrip().upper().startswith(('INSERT ','REPLACE ','UPDATE '))]
print(json.dumps({'rows':len(rows),'writes':len(writes)}))
