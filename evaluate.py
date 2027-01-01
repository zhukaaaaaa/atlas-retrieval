import argparse
from app import Search
import math,statistics,json
from pathlib import Path
cases=[
('en','Almaty Kazakhstan','Almaty'),('ru','Алматы Казахстан','Almaty'),('kk','Алматы Қазақстан','Almaty'),
('en','capital of France','Paris'),('ru','столица Франции','Paris'),('kk','Франция астанасы','Paris'),
('en','Tokyo Japan','Tokyo'),('ru','Токио Япония','Tokyo'),('kk','Токио Жапония','Tokyo'),
('en','capital of Germany','Berlin'),('ru','столица Германии','Berlin'),('kk','Германия астанасы','Berlin'),
('en','Tashkent Uzbekistan','Tashkent'),('ru','Ташкент Узбекистан','Tashkent'),('kk','Ташкент Өзбекстан','Tashkent'),
('en','capital of Italy','Rome'),('ru','столица Италии','Rome'),('kk','Италия астанасы','Rome')]
ids=dict(Almaty=1526384,Paris=2988507,Tokyo=1850147,Berlin=2950159,Tashkent=1512569,Rome=3169070)
parser = argparse.ArgumentParser()
parser.add_argument('--baseline', action='store_true', help='Disable capital lookup')
baseline = parser.parse_args().baseline
engine=Search(capital_lookup=not baseline)
report={}
for mode in ['bm25','dense','hybrid']:
    rows=[]
    engine.query('warmup',mode)
    for lang,q,target in cases:
        out=engine.query(q,mode)
        rank=next((i for i,r in enumerate(out['results'],1) if r['url']==f'https://www.geonames.org/{ids[target]}/'),None)
        rows.append(dict(lang=lang,q=q,target=target,rank=rank,ms=out['ms']))
    metrics=dict(recall10=round(statistics.mean(int(bool(r['rank'])) for r in rows),3),
        ndcg10=round(statistics.mean(1/math.log2(1+r['rank']) if r['rank'] else 0 for r in rows),3),
        median_ms=statistics.median(r['ms'] for r in rows),p95_ms=sorted(r['ms'] for r in rows)[math.ceil(.95*len(rows))-1])
    print(mode,metrics)
    report[mode]=dict(metrics=metrics,queries=rows)
report['bytes']={p.name:p.stat().st_size for p in Path('data').iterdir() if p.suffix in ('.npz','.db','.onnx','.json')}
Path('baseline_run.json' if baseline else 'updated_run.json').write_text(
    json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
