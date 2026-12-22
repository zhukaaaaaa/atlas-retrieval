import sqlite3, json
from pathlib import Path
import geonamescache
from babel import Locale

def build():
    Path('data').mkdir(exist_ok=True)
    gc=geonamescache.GeonamesCache(min_city_population=500)
    countries=gc.get_countries()
    locales=[Locale.parse(x) for x in ('en','ru','kk')]
    with sqlite3.connect('data/index.db') as db:
        db.executescript("""
        DROP TABLE IF EXISTS docs;
        CREATE VIRTUAL TABLE docs USING fts5(title, body, aliases, url UNINDEXED, pop UNINDEXED);
        """)
        for key,d in gc.get_cities().items():
            code=d['countrycode']
            names=[l.territories.get(code,code) for l in locales]
            aliases=list(dict.fromkeys(d['alternatenames']))
            capital=countries.get(code,{}).get('capital')
            label='Capital' if capital and capital in [d['name'],*aliases] else 'City'
            body=f"{label} in {names[0]} · Population {d['population']:,} · {d['timezone']}"
            db.execute('INSERT INTO docs VALUES(?,?,?,?,?)',(d['name'],body,
                ' '.join(names[1:]+aliases),'https://www.geonames.org/'+key+'/',d['population']))
        path=Path('data/pages.jsonl')
        if path.exists():
            for record in path.read_text(encoding='utf8').splitlines():
                p=json.loads(record)
                db.execute('INSERT INTO docs VALUES(?,?,?,?,?)',(p['title'],p['body'],'',p['url'],0))
        db.execute("INSERT INTO docs(docs) VALUES('optimize')")
        print(db.execute('SELECT count(*) FROM docs').fetchone())

if __name__=='__main__':
    build()
