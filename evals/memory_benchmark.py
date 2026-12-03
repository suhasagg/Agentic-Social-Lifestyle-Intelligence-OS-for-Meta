"""Small deterministic smoke evaluation, not a representative quality benchmark."""
import json
from lifecanvas.memory import enrich,retrieve
def main():
    examples=[("cinema films","movies"),("Italian pizza","dining"),("mountain hiking","outdoors"),("live concert jazz","music")]
    records=[enrich({"id":tag,"title":query,"note":"","tags":[tag]}) for query,tag in examples]
    ranks=[]
    for query,tag in examples:
        result=retrieve(records,query,limit=4)
        rank=next((i+1 for i,m in enumerate(result) if m["id"]==tag),0)
        ranks.append(rank)
    metrics={"cases":len(ranks),"recall_at_1":sum(r==1 for r in ranks)/len(ranks),"mrr":sum(1/r if r else 0 for r in ranks)/len(ranks)}
    print(json.dumps(metrics))
    if metrics["recall_at_1"]<.75:raise SystemExit(1)
if __name__=="__main__":main()
