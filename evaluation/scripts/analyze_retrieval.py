import argparse
from pathlib import Path
import pandas as pd

p=argparse.ArgumentParser()
p.add_argument('input_file', nargs='?', default='evaluation/results/retrieval_baseline_20261211T152010141419Z.jsonl')
a=p.parse_args()
f=Path(a.input_file)
df=pd.read_json(f,lines=True)
assert df.test_id.is_unique
metrics=['hit_at_1','hit_at_3','hit_at_5','complete_at_3','complete_at_5','precision_at_5','reciprocal_rank','latency_seconds']
answerable=df[df.answerable.eq(True)].copy()
summary=answerable.groupby('category')[metrics].mean().round(4)
summary.insert(0,'count',answerable.groupby('category').size())
print('--- Category-wise performance (answerable) ---')
print(summary.to_string())
fail=answerable[answerable.complete_at_5.ne(1) | answerable.hit_at_3.ne(1)]
cols=['test_id','category','query','reference_ids','hit_at_3','complete_at_5','top_score']
print('\n--- Retrieval failures / incomplete evidence ---')
print(fail[cols].to_string(index=False))
print('\n--- Unanswerable queries ---')
unknown=df[df.answerable.eq(False)]
print(unknown[['test_id','query','returned_count','top_score']].to_string(index=False))
print('\n--- Latency ---')
print(df.latency_seconds.describe(percentiles=[.5,.95]).round(4).to_string())
print('\n--- Score ranges (descriptive only) ---')
print(df.groupby('answerable').top_score.agg(['min','median','max']).to_string())
out=Path('evaluation/metrics'); out.mkdir(parents=True,exist_ok=True)
summary.to_csv(out/'retrieval_category_metrics.csv')
fail[cols].to_csv(out/'retrieval_failures.csv',index=False)
unknown[['test_id','query','returned_count','top_score']].to_csv(out/'retrieval_unanswerable.csv',index=False)
print('\nSaved 3 CSV reports in',out)
