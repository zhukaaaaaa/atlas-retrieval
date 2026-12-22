"""Single-origin breadth-first collector. Run only on a trusted seed."""
from collections import deque
from urllib.parse import urljoin,urlsplit,urldefrag
from urllib.robotparser import RobotFileParser
from pathlib import Path
import requests,time,json,sys
from bs4 import BeautifulSoup

def crawl(seed,limit):
    origin=urlsplit(seed)
    if origin.scheme not in ('http','https') or not origin.hostname:
        raise ValueError('Expected HTTP(S) URL')
    session=requests.Session()
    agent='AtlasResearchBot'
    session.headers['User-Agent']=agent
    rules=RobotFileParser()
    r=session.get(urljoin(seed,'/robots.txt'),timeout=12,allow_redirects=False)
    if r.status_code not in (200,404): raise RuntimeError('Cannot verify robots.txt')
    rules.parse(r.text.splitlines() if r.ok else [])
    queue=deque([seed])
    seen=set()
    bodies=set()
    delay=max(1,rules.crawl_delay(agent) or 0)
    while queue and len(seen)<limit:
        url=queue.popleft()
        if url in seen or not rules.can_fetch(agent,url):continue
        seen.add(url)
        time.sleep(delay)
        try:
            with session.get(url,timeout=12,stream=True,allow_redirects=False) as r:
                if r.status_code!=200 or 'text/html' not in r.headers.get('Content-Type',''):continue
                raw=r.raw.read(2000000,decode_content=True)
        except requests.RequestException:
            continue
        page=BeautifulSoup(raw,'html.parser')
        for link in page.select('a[href]'):
            dest=urldefrag(urljoin(url,link['href']))[0]
            if urlsplit(dest)[:2]==origin[:2] and len(queue)<limit*50:queue.append(dest)
        for tag in page.select('script,style,nav,footer,aside'):tag.decompose()
        body=' '.join((page.main or page).stripped_strings)
        if body and body not in bodies:
            bodies.add(body)
            yield dict(title=page.title.get_text(strip=True) if page.title else url,body=body,url=url)

if __name__=='__main__':
    Path('data').mkdir(exist_ok=True)
    records=list(crawl(sys.argv[1],int(sys.argv[2])))
    if records:
        Path('data/pages.jsonl').write_text(''.join(json.dumps(p)+'\n' for p in records),encoding='utf8')
    print(len(records),'unique pages')
