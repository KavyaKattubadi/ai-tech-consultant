import asyncio, hashlib, uuid, xml.etree.ElementTree as ET, base64
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
import httpx
from bs4 import BeautifulSoup
from .config import settings
from .db import connect, upsert_article
try:
    from anthropic import Anthropic
except ImportError:
    Anthropic = None

HEADERS = {"User-Agent": settings.user_agent}

async def get(client: httpx.AsyncClient, url: str, attempts: int = 3):
    last = None
    for n in range(attempts):
        try:
            r = await client.get(url, headers=HEADERS, timeout=30, follow_redirects=True)
            r.raise_for_status()
            return r
        except Exception as exc:
            last = exc
            if n < attempts - 1: await asyncio.sleep(2 ** n)
    raise RuntimeError(f"Could not fetch {url}: {last}")

async def sitemap_urls(client: httpx.AsyncClient, url: str, seen=None):
    seen = seen or set()
    if url in seen: return []
    seen.add(url)
    response = await get(client, url)
    root = ET.fromstring(response.text)
    ns = {'sm':'http://www.sitemaps.org/schemas/sitemap/0.9'}
    if root.tag.endswith('sitemapindex'):
        result=[]
        for node in root.findall('sm:sitemap/sm:loc', ns):
            result.extend(await sitemap_urls(client, node.text.strip(), seen))
        return result
    return [n.text.strip() for n in root.findall('.//sm:loc',ns) if n.text]

async def robots_allowed(client: httpx.AsyncClient, url: str):
    parsed=urlparse(url); robots_url=f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        r=await client.get(robots_url,headers=HEADERS,timeout=15)
        if r.status_code == 404: return True
        r.raise_for_status()
        parser=RobotFileParser(); parser.set_url(robots_url); parser.parse(r.text.splitlines())
        return parser.can_fetch(HEADERS['User-Agent'],url)
    except Exception:
        # Fail closed: do not crawl when robots policy cannot be checked.
        return False

async def parse_article(client: httpx.AsyncClient, url: str):
    response=await get(client,url)
    soup=BeautifulSoup(response.text,'html.parser')
    for tag in soup(['script','style','nav','footer','header','noscript']): tag.decompose()
    title=(soup.title.get_text(' ',strip=True) if soup.title else url)
    main=soup.find('main') or soup.find('article') or soup.body or soup
    content='\n'.join(x.strip() for x in main.stripped_strings)
    images=[]
    for img in main.find_all('img'):
        src=img.get('src') or img.get('data-src')
        if src:
            from urllib.parse import urljoin
            images.append(urljoin(url,src))
    return title,content,images

async def describe_screenshots(client: httpx.AsyncClient, image_urls: list[str]):
    if not settings.anthropic_api_key or Anthropic is None:
        return ""
    notes=[]
    anthropic=Anthropic(api_key=settings.anthropic_api_key)
    for image_url in image_urls[:3]:
        try:
            response=await client.get(image_url,headers=HEADERS,timeout=20,follow_redirects=True)
            response.raise_for_status()
            content_type=response.headers.get("content-type","").split(";")[0]
            if content_type not in ("image/jpeg","image/png","image/gif","image/webp"):
                continue
            if len(response.content)>5_000_000:
                continue
            block={"type":"image","source":{"type":"base64","media_type":content_type,"data":base64.b64encode(response.content).decode()}}
            msg=anthropic.messages.create(model=settings.claude_model,max_tokens=180,system="Describe only visible UI labels, controls, states, and steps that could help answer product-support questions. Do not infer hidden behavior.",messages=[{"role":"user","content":[block,{"type":"text","text":"Summarize this product screenshot for a support knowledge base."}]}])
            text=" ".join(b.text for b in msg.content if getattr(b,"type",None)=="text")
            notes.append(f"Image: {image_url}\nVisual notes: {text}")
        except Exception:
            continue
    return "\n\n".join(notes)

async def run_ingestion():
    run_id=str(uuid.uuid4())
    with connect() as con: con.execute('INSERT INTO ingestion_runs(run_id) VALUES(?)',(run_id,))
    stats={'run_id':run_id,'discovered':0,'added':0,'updated':0,'removed':0,'errors':0,'skipped':0}
    async with httpx.AsyncClient() as client:
        urls=await sitemap_urls(client,settings.sitemap_url)
        urls=list(dict.fromkeys(urls))[:settings.max_pages_per_run]
        stats['discovered']=len(urls)
        for url in urls:
            try:
                if not await robots_allowed(client,url): stats['skipped']+=1; continue
                title,content,images=await parse_article(client,url)
                digest=hashlib.sha256((title+'\n'+content+'\n'+'\n'.join(images)).encode()).hexdigest()
                state=upsert_article(url,title,content,digest,images,run_id)
                if state in ('added','updated'):
                    image_notes=await describe_screenshots(client,images)
                    enriched=content+'\n\nSCREENSHOT NOTES\n'+image_notes if image_notes else content
                    with connect() as con:
                        con.execute('UPDATE articles SET content=?,image_notes=? WHERE url=?',(enriched,image_notes,url))
                        con.execute('DELETE FROM article_fts WHERE url=?',(url,))
                        con.execute('INSERT INTO article_fts(url,title,content) VALUES(?,?,?)',(url,title,enriched))
                if state in ('added','updated'): stats[state]+=1
            except Exception as exc:
                stats['errors']+=1
                with connect() as con: con.execute('INSERT INTO ingestion_errors(run_id,url,error) VALUES(?,?,?)',(run_id,url,str(exc)))
            await asyncio.sleep(settings.crawl_delay_seconds)
    with connect() as con:
        # Only mark missing articles removed after a complete discovery/crawl pass without errors/skips.
        if stats['errors']==0 and stats['skipped']==0 and len(urls) < settings.max_pages_per_run:
            current=set(urls)
            rows=con.execute("SELECT url FROM articles WHERE status='active'").fetchall()
            missing=[r['url'] for r in rows if r['url'] not in current]
            for url in missing:
                con.execute("UPDATE articles SET status='removed' WHERE url=?",(url,))
                con.execute('DELETE FROM article_fts WHERE url=?',(url,))
            stats['removed']=len(missing)
        con.execute("UPDATE ingestion_runs SET finished_at=CURRENT_TIMESTAMP,discovered=?,added=?,updated=?,removed=?,errors=?,status='complete' WHERE run_id=?",(stats['discovered'],stats['added'],stats['updated'],stats['removed'],stats['errors'],run_id))
    return stats
