"""Offline regression runner; execute from repository root."""
import os, sys, subprocess, json, datetime
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path.cwd()
OUT = ROOT / 'evaluation/results'
OUT.mkdir(parents=True, exist_ok=True)
STAMP = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
SUITES = {
 'simulator_existing': 'backend/tests/test_customer_simulation.py',
 'simulator_contract': 'evaluation/scripts/test_simulator_independent.py',
 'simulator_tone': 'evaluation/scripts/test_demo_tone.py',
 'rag_contract': 'evaluation/scripts/test_rag_independent.py',
 'rag_client': 'backend/tests/test_rag_client.py',
 'sentiment_contract': 'evaluation/scripts/test_sentiment_contract.py',
}
report = {'run_id': STAMP, 'suites': {}}
try:
 report['commit'] = subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip()
except Exception:
 report['commit'] = 'unknown'
env = dict(os.environ, FORCE_MOCK_SUPABASE='true')
for name, path in SUITES.items():
 if not Path(path).is_file():
  report['suites'][name] = {'status':'pending', 'reason':'test file missing'}
  print(name, report['suites'][name], flush=True)
  continue
 xml = OUT / f'{STAMP}_{name}.xml'
 log = OUT / f'{STAMP}_{name}.log'
 with log.open('w') as f:
  result = subprocess.run([sys.executable,'-m','pytest',path,'-q','--tb=short',f'--junitxml={xml}'],env=env,stdout=f,stderr=subprocess.STDOUT)
 row = {'exit_code':result.returncode,'status':'passed' if result.returncode==0 else 'failed' if result.returncode==1 else 'runner_error','log':str(log.relative_to(ROOT))}
 if xml.exists():
  root=ET.parse(xml).getroot()
  suites=[root] if root.tag=='testsuite' else root.findall('testsuite')
  for key in ('tests','failures','errors','skipped'):
   row[key]=sum(int(s.get(key,0)) for s in suites)
  row['passed']=row['tests']-row['failures']-row['errors']-row['skipped']
 if row.get('skipped', 0) and row['status']=='passed':
  row['status']='partial'
 report['suites'][name]=row
 print(name, row, flush=True)
path=OUT / f'agent_regression_{STAMP}.json'
path.write_text(json.dumps(report,indent=2))
print('Report:',path)
sys.exit(1 if any(s['status']!='passed' for s in report['suites'].values()) else 0)
