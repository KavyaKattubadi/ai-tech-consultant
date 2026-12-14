import sqlite3
from pathlib import Path
from contextlib import contextmanager
from .config import settings

@contextmanager
def connect():
    Path(settings.database_path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(settings.database_path)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()

def init_db():
    with connect() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS articles(
          url TEXT PRIMARY KEY, title TEXT NOT NULL, content TEXT NOT NULL,
          content_hash TEXT NOT NULL, image_urls TEXT NOT NULL DEFAULT '',
          image_notes TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'active',
          fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, last_seen_run TEXT
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS article_fts USING fts5(url UNINDEXED,title,content);
        CREATE TABLE IF NOT EXISTS ingestion_runs(
          run_id TEXT PRIMARY KEY, started_at TEXT DEFAULT CURRENT_TIMESTAMP,
          finished_at TEXT, discovered INTEGER DEFAULT 0, added INTEGER DEFAULT 0,
          updated INTEGER DEFAULT 0, removed INTEGER DEFAULT 0, errors INTEGER DEFAULT 0,
          status TEXT DEFAULT 'running'
        );
        CREATE TABLE IF NOT EXISTS ingestion_errors(id INTEGER PRIMARY KEY, run_id TEXT, url TEXT, error TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS escalations(id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT NOT NULL, context TEXT NOT NULL, status TEXT DEFAULT 'open', expert_answer TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, resolved_at TEXT);
        CREATE TABLE IF NOT EXISTS expert_memory(id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT, answer TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        ''')

def upsert_article(url: str, title: str, content: str, digest: str, images: list[str], run_id: str):
    with connect() as con:
        old = con.execute('SELECT content_hash FROM articles WHERE url=?', (url,)).fetchone()
        if old is not None and old['content_hash'] == digest:
            con.execute("UPDATE articles SET status='active',last_seen_run=?,fetched_at=CURRENT_TIMESTAMP WHERE url=?",(run_id,url))
            return 'unchanged'
        state = 'added' if old is None else 'updated'
        con.execute("""INSERT INTO articles(url,title,content,content_hash,image_urls,image_notes,status,last_seen_run,fetched_at)
          VALUES(?,?,?,?,?,'','active',?,CURRENT_TIMESTAMP)
          ON CONFLICT(url) DO UPDATE SET title=excluded.title,content=excluded.content,
          content_hash=excluded.content_hash,image_urls=excluded.image_urls,image_notes='',status='active',
          last_seen_run=excluded.last_seen_run,fetched_at=CURRENT_TIMESTAMP""",
          (url,title,content,digest,'\n'.join(images),run_id))
        con.execute('DELETE FROM article_fts WHERE url=?',(url,))
        con.execute('INSERT INTO article_fts(url,title,content) VALUES(?,?,?)',(url,title,content))
        return state
