"""Medición sintética y aislada: python tests/benchmark_t15.py."""
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


def seed_history():
    with server.conn() as c:
        c.executemany('INSERT INTO table_sessions(id,table_no,opened,closed) VALUES(?,?,1,2)',
                      [(i, (i-1)%35+1) for i in range(1,1001)])
        headers, batches, lines = [], [], []
        for i in range(1,10001):
            session=(i-1)%1000+1
            table=(session-1)%35+1
            headers.append((i,table,session))
            batches.append((i,table,i,session))
            for j,(name,station) in enumerate((('Almeja Chirla (Ración)','cocina'),('Croquetas','cocina'),('Montadito de lomo (Solo)','montaditos'))):
                lines.append(((i-1)*3+j+1,table,name,station,i,i))
        c.executemany('INSERT INTO command_headers(id,table_no,created,session_id) VALUES(?,?,1,?)',headers)
        c.executemany('INSERT INTO batches(id,table_no,created,manual_pause,activated,picked,command_id,session_id) VALUES(?,?,1,0,1,2,?,?)',batches)
        c.executemany('INSERT INTO orders(id,table_no,product,station,qty,created,picked,batch,command_id) VALUES(?,?,?,?,2,1,2,?,?)',lines)
        c.execute('INSERT INTO table_sessions(id,table_no,opened) VALUES(1001,7,3)')
        c.execute('INSERT INTO command_headers(id,table_no,created,session_id) VALUES(10001,7,3,1001)')
        c.execute('INSERT INTO batches(id,table_no,created,command_id,session_id) VALUES(10001,7,3,10001,1001)')
        c.executemany('INSERT INTO orders(id,table_no,product,station,qty,created,batch,command_id) VALUES(?,7,?,?,2,3,10001,10001)',
                      [(30001,'Almeja Chirla (Ración)','cocina'),(30002,'Croquetas','cocina'),(30003,'Montadito de lomo (Solo)','montaditos')])
        c.execute('ANALYZE')


def measure(samples=7):
    results={}
    for name,history in (('full',True),('active',False)):
        times=[]
        for _ in range(samples):
            start=time.perf_counter()
            snapshot=server.state(history=history)
            encoded=json.dumps(snapshot,ensure_ascii=False).encode('utf-8')
            times.append((time.perf_counter()-start)*1000)
        results[name]={'orders':len(snapshot['orders']),'commands':len(snapshot['commands']),
                       'batches':len(snapshot['batches']),'sessions':len(snapshot['sessions']),
                       'bytes':len(encoded),'median_ms':round(statistics.median(times),3),'max_ms':round(max(times),3)}
    with server.conn() as c:
        results['query_plan']=[row['detail'] for row in c.execute('EXPLAIN QUERY PLAN '+server.LIVE_ORDERS)]
    results['samples']=samples
    return results


if __name__=='__main__':
    original=server.DB
    try:
        with tempfile.TemporaryDirectory(prefix='el-guiti-benchmark-') as directory:
            server.DB=str(Path(directory)/'synthetic.db');server.init();seed_history()
            print(json.dumps(measure(),ensure_ascii=False,indent=2))
    finally:
        server.DB=original
