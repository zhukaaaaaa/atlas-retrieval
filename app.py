import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
from dense import Encoder,np,sqlite3,time
import re,json
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from pathlib import Path

class Search:
    def __init__(self):
        self.encoder=Encoder()
        with np.load('data/vectors.npz') as data:
            self.ids=data['ids']
            self.v=data['vectors']
        self.total=sqlite3.connect('data/index.db').execute('select count(*) from docs').fetchone()[0]

    def query(self,q,mode='hybrid',k=10):
        start=time.perf_counter()
        terms=re.findall(r'\w+',q.lower())[:16]
        if not terms or len(q)>256 or mode not in ('hybrid','dense','bm25') or not 1<=k<=50:
            raise ValueError('Invalid query, mode or k')
        db=sqlite3.connect('data/index.db')
        ranks={}
        if mode!='dense':
            expr=' OR '.join('"'+x+'"' for x in terms)
            hits=db.execute('SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY bm25(docs,6,1,2),pop DESC LIMIT 60',(expr,))
            for i,(key,) in enumerate(hits,1):ranks[key]={'bm25':i}
        if mode!='bm25':
            scores=self.v@self.encoder.encode([q])[0]
            for i,j in enumerate(np.argsort(-scores)[:60],1):
                ranks.setdefault(int(self.ids[j]),{})['dense']=i
        def score(key):
            return sum(1/(12+r) for r in ranks[key].values())
        results=[]
        for key in sorted(ranks,key=score,reverse=True)[:k]:
            title,body,url=db.execute('select title,body,url from docs where rowid=?',(key,)).fetchone()
            results.append(dict(id=key,title=title,snippet=body[:270],url=url,ranks=ranks[key]))
        db.close()
        return dict(total=self.total,dense=len(self.ids),ms=round(1000*(time.perf_counter()-start),2),results=results)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        u=urlsplit(self.path)
        if u.path=='/':
            self.reply(200,Path('index.html').read_bytes(),'text/html')
            return
        try:
            a=parse_qs(u.query)
            if u.path=='/search':
                data=engine.query(a.get('q',[''])[0],a.get('mode',['hybrid'])[0],int(a.get('k',[10])[0]))
            elif re.fullmatch('/contents/[0-9]+',u.path):
                row=sqlite3.connect('data/index.db').execute('select title,body,url from docs where rowid=?',(int(u.path.split('/')[-1]),)).fetchone()
                if not row:return self.send_error(404)
                data=dict(zip(('title','text','url'),row))
            else:return self.send_error(404)
            self.reply(200,json.dumps(data).encode())
        except (ValueError,OverflowError):
            self.reply(400,b'{"error":"Invalid request"}')

    def reply(self,status,data,mime='application/json'):
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

if __name__=='__main__':
    engine=Search()
    print('http://127.0.0.1:8765',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8765),Handler).serve_forever()
