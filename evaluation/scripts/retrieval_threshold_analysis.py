from pathlib import Path
import pandas as pd

p=Path('evaluation/results/retrieval_baseline_20261211T152010141419Z.jsonl')
df=pd.read_json(p,lines=True)
assert len(df)==50 and df.status.eq('PASS').all()
a=df[df.answerable]; u=df[~df.answerable]
rows=[]
for t in [0,.10,.15,.20,.225,.25,.30,.35,.40,.50]:
    accepted=a.top_score.ge(t)
    rows.append(dict(threshold=t,answerable_acceptance=accepted.mean(),unanswerable_rejection=u.top_score.lt(t).mean(),complete_answer_retained_at_5=(accepted & a.complete_at_5.eq(1)).mean()))
out=pd.DataFrame(rows)
print(out.round(4).to_string(index=False))
path=Path('evaluation/metrics/retrieval_threshold_analysis.csv'); path.parent.mkdir(parents=True,exist_ok=True); out.to_csv(path,index=False)
print('\nSaved:',path)
print('Exploratory query-level gate only; not independent validation or chunk filtering.')
