"""Optional persistent Neo4j property graph, isolated by hashed tenant key.

Only solo workflow data enters the graph. The owner snapshot is transactionally rebuilt
from the authoritative catalog, explicit profile tags and recalled memory metadata.
"""
import hashlib
from .config import setting
def enabled(): return bool(setting("LC_NEO4J_URI"))
def owner_key(user): return hashlib.sha256(user.encode()).hexdigest()
def driver():
    from neo4j import GraphDatabase
    return GraphDatabase.driver(setting("LC_NEO4J_URI"),auth=(setting("LC_NEO4J_USER"),setting("LC_NEO4J_PASSWORD")),connection_timeout=5)
def rebuild(user,profiles,catalog,memories):
    if not enabled(): return None
    tenant=owner_key(user)
    links=[]
    for p in profiles:
        for t in p.get("interests",[]): links.append({"kind":"profile","id":"self","tag":t.casefold()})
    for e in catalog:
        for t in e["tags"]: links.append({"kind":"experience","id":e["id"],"tag":t.casefold()})
    for m in memories:
        for t in m.get("tags",[]): links.append({"kind":"memory","id":m["id"],"tag":t.casefold()})
    def txfn(tx):
        tx.run("MERGE (r:CanvasRoot {tenant:$tenant}) SET r.updated=timestamp()",tenant=tenant).consume()
        tx.run("MATCH (n:CanvasNode {tenant:$tenant}) DETACH DELETE n",tenant=tenant).consume()
        tx.run("""UNWIND $links AS row
          MERGE (n:CanvasNode {tenant:$tenant,kind:row.kind,key:row.id})
          MERGE (t:CanvasNode {tenant:$tenant,kind:'tag',key:row.tag})
          MERGE (n)-[:HAS_TAG]->(t)""",tenant=tenant,links=links).consume()
        rows=tx.run("""MATCH (p:CanvasNode {tenant:$tenant})-[:HAS_TAG]->(t:CanvasNode {tenant:$tenant,kind:'tag'})<-[:HAS_TAG]-(e:CanvasNode {tenant:$tenant,kind:'experience'})
          WHERE p.kind IN ['profile','memory'] RETURN DISTINCT e.key AS id ORDER BY id LIMIT 300""",tenant=tenant)
        return [r["id"] for r in rows]
    with driver() as d:
        with d.session(database=setting("LC_NEO4J_DATABASE") or "neo4j") as s: return s.execute_write(txfn)
def erase(user):
    if not enabled(): return
    with driver() as d:
        with d.session(database=setting("LC_NEO4J_DATABASE") or "neo4j") as s:
            s.run("MATCH (n:CanvasNode {tenant:$tenant}) DETACH DELETE n",tenant=owner_key(user)).consume()
            s.run("MATCH (n:CanvasRoot {tenant:$tenant}) DETACH DELETE n",tenant=owner_key(user)).consume()
