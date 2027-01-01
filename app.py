import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
from dense import Encoder,np,sqlite3,time
import re,json
import hashlib
import secrets
import redis
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from contextlib import asynccontextmanager
from urllib.parse import parse_qs
from pathlib import Path
from contextlib import closing
import logging
from capitals import CapitalLookup
from reranker import BatchRanker, Busy, CrossEncoder, WINDOW
from telemetry import SearchMetrics
from prometheus_client import start_http_server

NEURAL = ('rerank', 'adaptive')

def unique_city(db, query):
    """For Kazakh '<name> қаласы', trust only an unambiguous GeoNames hit."""
    match = re.fullmatch(r'\s*([а-яёәғқңөұүһі]{2,})\s+қаласы[?.!]?\s*', query.casefold())
    if not match:
        return None
    rows = db.execute(
        "SELECT rowid FROM docs WHERE docs MATCH ? AND url LIKE 'https://www.geonames.org/%' LIMIT 2",
        ('{title aliases} : "' + match[1] + '"',)
    ).fetchall()
    return rows[0][0] if len(rows) == 1 else None

class Search:
    def __init__(self, *, capital_lookup=True, reranker=None, cache=None):
        self.cache = cache
        self.prefix = secrets.token_hex(12)
        self.reranker = reranker
        self.encoder=Encoder()
        with np.load('data/vectors.npz') as data:
            self.ids=data['ids']
            self.v=data['vectors']
        if len(self.ids) != len(self.v):
            raise ValueError('Document IDs and vectors do not match')
        with closing(connect()) as db:
            self.total = db.execute('select count(*) from docs').fetchone()[0]
            self.capitals = CapitalLookup(db) if capital_lookup else None

    def query(self,q,mode='hybrid',k=10):
        start=time.perf_counter()
        terms=re.findall(r'\w+',q.lower())[:16]
        if not terms or len(q)>256 or mode not in ('hybrid','dense','bm25',*NEURAL) or not 1<=k<=50:
            raise ValueError('Invalid query, mode or k')
        if mode in NEURAL and self.reranker is None:
            raise Busy("Cross-encoder disabled")
        state = 'off'
        if self.cache is not None:
            key = "atlas:" + self.prefix + ":" + hashlib.sha256(
                json.dumps([q,mode,k]).encode()).hexdigest()
            try:
                raw = self.cache.get(key)
                if raw:
                    cached = json.loads(raw)
                    if isinstance(cached, dict) and isinstance(cached.get("results"), list):
                        return dict(cached, cache="hit", ms=round(1000*(time.perf_counter()-start),2))
                state = "miss"
            except (redis.RedisError, ValueError):
                state = "unavailable"
        with closing(connect()) as db:
            result = self._rank(db, q, terms, mode, k)
        if state == "miss" and not result.get("fallback"):
            try:
                self.cache.setex(key, 120, json.dumps(result))
            except redis.RedisError:
                state = "unavailable"
        return dict(result, cache=state, ms=round(1000*(time.perf_counter()-start),2))

    def _rank(self, db, q, terms, mode, k):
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
        ordered = sorted(ranks,key=score,reverse=True)
        pinned = None
        if mode in ('hybrid', *NEURAL):
            pinned = self.capitals.resolve(q) if self.capitals else None
            reason = 'capital'
            if pinned is None:
                pinned = unique_city(db, q)
                reason = 'city'
            if pinned is not None:
                ranks.setdefault(pinned, {})[reason] = 1
                ordered = [pinned] + [key for key in ordered if key != pinned]
        results=[]
        use_model = mode in NEURAL
        if mode == 'adaptive' and ordered:
            fields = db.execute('select title,body,aliases from docs where rowid=?',
                                (ordered[0],)).fetchone()
            tokens = set(re.findall(r'\w+', ' '.join(fields).casefold()))
            use_model = pinned is None and not set(re.findall(r'\w+', q.casefold())) <= tokens
        depth = max(k, WINDOW) if use_model else k
        for key in ordered[:depth]:
            title,body,url=db.execute('select title,body,url from docs where rowid=?',(key,)).fetchone()
            results.append(dict(id=key,title=title,snippet=body[:270],url=url,ranks=ranks[key]))
        if use_model:
            offset = int(pinned is not None)
            pool = results[offset:WINDOW]
            if pool:
                docs = [r['title'] + ' ' + r['snippet'].split(' · ')[0] for r in pool]
                try:
                    scores = self.reranker.score(q, docs)
                except Busy:
                    if mode != "adaptive":
                        raise
                    return dict(total=self.total, dense=len(self.ids), fallback="hybrid",
                                results=results[:k])
                for i, (row, value) in enumerate(zip(pool, scores, strict=True), offset+1):
                    row['ranks']['hybrid'] = i
                    row['logit'] = value
                results[offset:WINDOW] = sorted(pool, key=lambda r: -r['logit'])
        return dict(total=self.total, dense=len(self.ids), results=results[:k])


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



def create_app():
    metrics = SearchMetrics()
    ranker = BatchRanker(CrossEncoder(), metrics) if os.getenv("ATLAS_RERANK") == "1" else None
    port = int(os.getenv("ATLAS_REDIS_PORT", "0"))
    cache = redis.Redis(host="127.0.0.1", port=port, socket_timeout=.05,
                        socket_connect_timeout=.05, retry=redis.retry.Retry(
                            redis.backoff.NoBackoff(), 0)) if port else None
    engine = Search(reranker=ranker, cache=cache)

    @asynccontextmanager
    async def lifespan(api):
        yield
        if ranker:
            ranker.close()
        if cache is not None:
            cache.close()

    api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    api.state.metrics = metrics
    api.state.engine = engine

    @api.middleware("http")
    async def measure(request: Request, call_next):
        start = time.perf_counter()
        if len(request.scope["query_string"]) > 4096:
            response = JSONResponse({"error": "Request too long"}, status_code=414)
        else:
            response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'; style-src 'unsafe-inline'; "
            "script-src " + request.state.script_policy
            if hasattr(request.state, "script_policy") else "default-src 'none'; frame-ancestors 'none'"
        )
        route = request.scope.get("route")
        metric(getattr(route, "name", "unknown"), response.status_code, start)
        return response

    @api.get("/")
    def index(request: Request):
        page = Path("index.html").read_text(encoding="utf8")
        if ranker:
            page = page.replace('</select>', '<option value="rerank">Hybrid + Cross-encoder</option>'
                                '<option value="adaptive">Adaptive</option></select>')
        nonce = secrets.token_urlsafe(24)
        request.state.script_policy = f"'nonce-{nonce}'"
        return HTMLResponse(page.replace('<script>', f'<script nonce="{nonce}">'))

    @api.get("/health")
    def health():
        return {"status": "ok"}

    @api.get("/ready")
    def ready():
        with closing(connect()) as db:
            ok = bool(db.execute("SELECT rowid FROM docs LIMIT 1").fetchone() and len(engine.ids))
        return JSONResponse({"ready": ok}, status_code=200 if ok else 503)

    @api.get("/search")
    def search(request: Request):
        start = time.perf_counter()
        mode, status, result = None, 500, {}
        metrics.active.inc()
        try:
            args = parse_qs(request.url.query, keep_blank_values=True, max_num_fields=20)
            mode = args.get("mode", ["hybrid"])[0]
            result = engine.query(args.get("q", [""])[0], mode, int(args.get("k", [10])[0]))
            status = 200
        except Busy as exc:
            status, result = 503, {"error": str(exc)}
        except (ValueError, OverflowError):
            status, result = 400, {"error": "Invalid request"}
        except Exception:
            logging.exception("Atlas search failed")
            result = {"error": "Internal server error"}
        finally:
            metrics.active.dec()
            metrics.observe(mode, status, time.perf_counter()-start, result)
        return JSONResponse(result, status_code=status)

    @api.get("/contents/{doc_id}")
    def contents(doc_id: str):
        if re.fullmatch("[0-9]{1,18}", doc_id):
            with closing(connect()) as db:
                row = db.execute("select title,body,url from docs where rowid=?", (int(doc_id),)).fetchone()
            if row:
                return dict(zip(("title", "text", "url"), row))
        return JSONResponse({"error": "Not found"}, status_code=404)

    return api


if __name__ == "__main__":
    app = create_app()
    port = int(os.getenv("ATLAS_METRICS_PORT", "0"))
    if port:
        start_http_server(port, addr="127.0.0.1", registry=app.state.metrics.registry)
    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8765")),
                access_log=False, backlog=256, ws="none", proxy_headers=False)
