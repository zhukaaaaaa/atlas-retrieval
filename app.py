import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
from dense import Encoder,np,sqlite3,time
import re,json
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from pathlib import Path
from contextlib import closing
import logging

class Search:
    def __init__(self):
        self.encoder=Encoder()
        with np.load('data/vectors.npz') as data:
            self.ids=data['ids']
            self.v=data['vectors']
        if len(self.ids) != len(self.v):
            raise ValueError('Document IDs and vectors do not match')
        with closing(connect()) as db:
            self.total = db.execute('select count(*) from docs').fetchone()[0]

    def query(self,q,mode='hybrid',k=10):
        start=time.perf_counter()
        terms=re.findall(r'\w+',q.lower())[:16]
        if not terms or len(q)>256 or mode not in ('hybrid','dense','bm25') or not 1<=k<=50:
            raise ValueError('Invalid query, mode or k')
        with closing(connect()) as db:
            return self._rank(db, q, terms, mode, k, start)

    def _rank(self, db, q, terms, mode, k, start):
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
        return dict(total=self.total,dense=len(self.ids),ms=round(1000*(time.perf_counter()-start),2),results=results)


def connect():
    return sqlite3.connect('file:data/index.db?mode=ro', uri=True)


def metric(route, status, start):
    record = {
        'Service': 'Atlas', 'Route': route, 'status': status,
        'LatencyMs': round((time.perf_counter() - start) * 1000, 3),
        'Requests': 1, 'Errors': int(status >= 500)
    }
    if os.getenv('ATLAS_EMF') == '1':
        record['_aws'] = {
            'Timestamp': int(time.time() * 1000),
            'CloudWatchMetrics': [{
                'Namespace': 'Atlas', 'Dimensions': [['Service', 'Route']],
                'Metrics': [{'Name': name, 'Unit': unit} for name, unit in
                            [('LatencyMs', 'Milliseconds'), ('Requests', 'Count'), ('Errors', 'Count')]]
            }]
        }
    print(json.dumps(record), flush=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Avoid recording user search phrases in access logs.
        pass

    def do_GET(self):
        start = time.perf_counter()
        self.route = 'unknown'
        try:
            status, data, mime = self.dispatch()
        except (ValueError, OverflowError):
            status, data, mime = 400, {'error': 'Invalid request'}, None
        except Exception:
            logging.exception('Atlas request failed on %s', self.route)
            status, data, mime = 500, {'error': 'Internal server error'}, None
        try:
            if not mime:
                data = json.dumps(data).encode()
            self.send_response(status)
            self.send_header('Content-Type', (mime or 'application/json') + '; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        finally:
            metric(self.route, status, start)

    def dispatch(self):
        u = urlsplit(self.path)
        if u.path == '/':
            self.route = 'index'
            return 200, Path('index.html').read_bytes(), 'text/html'
        if u.path == '/health':
            self.route = 'health'
            return 200, {'status': 'ok'}, None
        if u.path == '/ready':
            self.route = 'ready'
            with closing(connect()) as db:
                found = db.execute('SELECT rowid FROM docs LIMIT 1').fetchone()
            ok = bool(found and len(self.server.engine.ids))
            return (200 if ok else 503), {'ready': ok}, None
        if u.path == '/search':
            self.route = 'search'
            args = parse_qs(u.query, keep_blank_values=True, max_num_fields=20)
            mode = args.get('mode', ['hybrid'])[0]
            k = int(args.get('k', [10])[0])
            return 200, self.server.engine.query(args.get('q', [''])[0], mode, k), None
        if re.fullmatch('/contents/[0-9]+', u.path):
            self.route = 'contents'
            with closing(connect()) as db:
                row = db.execute('SELECT title,body,url FROM docs WHERE rowid=?',
                                 (int(u.path.split('/')[-1]),)).fetchone()
            if row:
                return 200, dict(zip(('title', 'text', 'url'), row)), None
        return 404, {'error': 'Not found'}, None


def create_server(host='127.0.0.1', port=8765):
    engine = Search()
    server = ThreadingHTTPServer((host, port), Handler)
    server.engine = engine
    return server


if __name__ == '__main__':
    with create_server(os.getenv('HOST', '127.0.0.1'), int(os.getenv('PORT', '8765'))) as server:
        server.serve_forever()
