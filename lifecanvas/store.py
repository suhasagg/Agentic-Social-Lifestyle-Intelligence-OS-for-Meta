import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager

class Store:
    def __init__(self, path=None):
        self.path = path or os.getenv("LC_DB","lifecanvas.db")
        self.dsn = None if path else os.getenv("LC_POSTGRES_DSN") or None
        self.vector_enabled = bool(self.dsn and os.getenv("LC_PGVECTOR","").lower()=="true")
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS objects(
              owner TEXT NOT NULL, kind TEXT NOT NULL, id TEXT NOT NULL,
              body TEXT NOT NULL, PRIMARY KEY(owner,kind,id));
            CREATE TABLE IF NOT EXISTS actions(
              owner TEXT NOT NULL,id TEXT PRIMARY KEY,body TEXT NOT NULL,
              state TEXT NOT NULL, result TEXT, created REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS audit(
              owner TEXT NOT NULL,event TEXT NOT NULL,ref TEXT NOT NULL,at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS webhook_receipts(
              digest TEXT PRIMARY KEY, received REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS event_log(
              owner TEXT NOT NULL,id TEXT PRIMARY KEY,kind TEXT NOT NULL,body TEXT NOT NULL,created REAL NOT NULL);
            """)
            if self.vector_enabled:
                db.execute("CREATE EXTENSION IF NOT EXISTS vector")
                db.execute("CREATE TABLE IF NOT EXISTS memory_vectors(owner TEXT NOT NULL,id TEXT NOT NULL,embedding vector(256) NOT NULL,PRIMARY KEY(owner,id))")
                db.execute("CREATE INDEX IF NOT EXISTS memory_vectors_hnsw ON memory_vectors USING hnsw (embedding vector_cosine_ops)")
    @contextmanager
    def connect(self):
        if self.dsn:
            import psycopg
            from psycopg.rows import dict_row
            with psycopg.connect(self.dsn,row_factory=dict_row) as conn:
                yield PGConnection(conn)
            return
        db=sqlite3.connect(self.path,timeout=10)
        db.row_factory=sqlite3.Row
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA busy_timeout=10000")
            with db:
                yield db
        finally:
            db.close()
    def put(self,owner,kind,key,body):
        with self.connect() as db:
            db.execute("INSERT INTO objects VALUES(?,?,?,?) ON CONFLICT(owner,kind,id) DO UPDATE SET body=excluded.body",
                       (owner,kind,key,json.dumps(body)))
            if self.vector_enabled and kind=="memory" and body.get("local_vector"):
                db.execute("INSERT INTO memory_vectors VALUES(?,?,?::vector) ON CONFLICT(owner,id) DO UPDATE SET embedding=excluded.embedding",(owner,key,json.dumps(body["local_vector"])))
    def get(self,owner,kind,key):
        with self.connect() as db:
            row=db.execute("SELECT body FROM objects WHERE owner=? AND kind=? AND id=?",(owner,kind,key)).fetchone()
        return json.loads(row["body"]) if row else None
    def list(self,owner,kind):
        with self.connect() as db:
            rows=db.execute("SELECT body FROM objects WHERE owner=? AND kind=? ORDER BY id LIMIT 1000",(owner,kind)).fetchall()
        return [json.loads(r["body"]) for r in rows]
    def delete(self,owner,kind,key):
        with self.connect() as db:
            db.execute("DELETE FROM objects WHERE owner=? AND kind=? AND id=?",(owner,kind,key))
            if self.vector_enabled and kind=="memory": db.execute("DELETE FROM memory_vectors WHERE owner=? AND id=?",(owner,key))
    def audit(self,owner,event,ref):
        with self.connect() as db:
            db.execute("INSERT INTO audit VALUES(?,?,?,?)",(owner,event,ref,time.time()))
    def propose(self,owner,body):
        key=str(uuid.uuid4())
        with self.connect() as db:
            db.execute("INSERT INTO actions VALUES(?,?,?,'pending',NULL,?)",
                       (owner,key,json.dumps(body),time.time()))
            db.execute("INSERT INTO audit VALUES(?,?,?,?)",(owner,"proposed",key,time.time()))
        return key
    def action(self,owner,key):
        with self.connect() as db:
            row=db.execute("SELECT * FROM actions WHERE owner=? AND id=?",(owner,key)).fetchone()
        if not row: return None
        return {"id":key,"body":json.loads(row["body"]),"state":row["state"],
                "result":json.loads(row["result"]) if row["result"] else None}
    def transition(self,owner,key,old,new,result=None):
        with self.connect() as db:
            updated=db.execute("UPDATE actions SET state=?,result=? WHERE owner=? AND id=? AND state=?",
              (new,json.dumps(result) if result is not None else None,owner,key,old)).rowcount
            if updated:
                db.execute("INSERT INTO audit VALUES(?,?,?,?)",(owner,new,key,time.time()))
        return bool(updated)
    def receipt(self,digest):
        with self.connect() as db:
            return bool(db.execute("INSERT OR IGNORE INTO webhook_receipts VALUES(?,?)",(digest,time.time())).rowcount)
    def erase(self,owner):
        with self.connect() as db:
            if self.vector_enabled: db.execute("DELETE FROM memory_vectors WHERE owner=?",(owner,))
            for table in ("objects","actions","audit","event_log"):
                db.execute("DELETE FROM "+table+" WHERE owner=?",(owner,))

    def memory_candidates(self,owner,query):
        if not self.vector_enabled: return self.list(owner,"memory")
        from .memory import feature_vector
        with self.connect() as db:
            # Top local vector neighbors plus the bounded lexical pool. Every query filters owner.
            ids=db.execute("SELECT id FROM memory_vectors WHERE owner=? ORDER BY embedding <=> ?::vector LIMIT 100",(owner,json.dumps(feature_vector(query)))).fetchall()
        merged={m["id"]:m for m in self.list(owner,"memory")}
        for row in ids:
            if row["id"] not in merged:
                m=self.get(owner,"memory",row["id"])
                if m: merged[m["id"]]=m
        return list(merged.values())
    def all_ids(self,owner,kind):
        with self.connect() as db:
            return [r["id"] for r in db.execute("SELECT id FROM objects WHERE owner=? AND kind=?",(owner,kind)).fetchall()]
    def cas(self,owner,kind,key,old,new):
        with self.connect() as db:
            return bool(db.execute("UPDATE objects SET body=? WHERE owner=? AND kind=? AND id=? AND body=?",
               (json.dumps(new),owner,kind,key,json.dumps(old))).rowcount)
    def insert(self,owner,kind,key,body):
        with self.connect() as db:
            return bool(db.execute("INSERT INTO objects VALUES(?,?,?,?) ON CONFLICT(owner,kind,id) DO NOTHING",
               (owner,kind,key,json.dumps(body))).rowcount)
    def emit(self,owner,kind,body):
        key=str(uuid.uuid4())
        with self.connect() as db:
            db.execute("INSERT INTO event_log VALUES(?,?,?,?,?)",(owner,key,kind,json.dumps(body),time.time()))
        return key
    def events(self,owner):
        with self.connect() as db:
            rows=db.execute("SELECT id,kind,body,created FROM event_log WHERE owner=? ORDER BY created DESC LIMIT 100",(owner,)).fetchall()
        return [{**dict(r),"body":json.loads(r["body"])} for r in rows]

class PGConnection:
    def __init__(self,conn): self.conn=conn
    def execute(self,query,params=()):
        if query.startswith("INSERT OR IGNORE INTO webhook_receipts"):
            query=query.replace("INSERT OR IGNORE","INSERT")+" ON CONFLICT DO NOTHING"
        return self.conn.execute(query.replace("?","%s"),params)
    def executescript(self,script):
        for sql in script.split(";"):
            if sql.strip(): self.conn.execute(sql.replace(" REAL "," DOUBLE PRECISION "))
