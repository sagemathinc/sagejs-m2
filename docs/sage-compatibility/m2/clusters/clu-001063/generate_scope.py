#!/usr/bin/env python3
import argparse,gzip,glob,json
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def rows(pattern):
 for p in glob.glob(str(ROOT/pattern)):
  with gzip.open(p,'rt') as f:
   for line in f:yield json.loads(line)
def build():
 r=next(x for x in rows('docs/sage-compatibility/generated/sage-10.9/clusters/reviewed-clusters-*.jsonl.gz') if x['id']=='clu-001063');ids=set(r['operationIds'])
 ops=sorted((x for x in rows('docs/sage-compatibility/generated/sage-10.9/clusters/canonical-operations-*.jsonl.gz') if x['id'] in ids),key=lambda x:x['id']);wanted={i for x in ops for i in x['occurrenceIds']};occ=sorted((x for x in rows('docs/sage-compatibility/generated/sage-10.9/clusters/input-occurrences-*.jsonl.gz') if x['id'] in wanted),key=lambda x:x['id'])
 pilot=json.loads((ROOT/'docs/sage-compatibility/m2/pilot-selection.json').read_text());c=next(x for x in pilot['clusters'] if x['clusterId']=='clu-001063')
 import hashlib
 artifact=ROOT/'docs/sage-compatibility/generated/sage-10.9/backend-attribution/backend-clues.jsonl.gz';clues=[]
 with gzip.open(artifact,'rt') as f:
  for row,line in enumerate(f,1):
   x=json.loads(line);provider=x['provider']['id'];module=x['ownership']['sourceModule']
   if module=='sage.rings.polynomial.multi_polynomial_ideal' and provider in {'singular','msolve'}:
    clues.append({'jsonlRow':row,'rowSha256':hashlib.sha256(line.encode()).hexdigest(),'clue':x,'disposition':'required-portable-fallback; static clue is not dynamic call proof'})
 return {'schemaVersion':2,'clusterId':'clu-001063','counts':{'operations':len(ops),'occurrences':len(occ),'providerClueRows':len(clues)},'reviewAuthority':r['review'],'providerAuthority':{'path':str(artifact.relative_to(ROOT)),'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest()},'operations':ops,'occurrences':occ,'providerClueRows':clues,'dependencyEdges':c['dependencyEdges'],'gates':{'exactIds':{x['id'] for x in ops}==ids,'exactOccurrences':{x['id'] for x in occ}==set(r['occurrenceIds']),'exactCounts':len(ops)==30 and len(occ)==30,'exactProviderCounts':sum(x['clue']['provider']['id']=='singular' for x in clues)==71 and sum(x['clue']['provider']['id']=='msolve' for x in clues)==4,'everyClueRowDispositioned':len(clues)==75 and all(x['disposition'] and x['clue']['clueId'] for x in clues)}}
def main():
 a=argparse.ArgumentParser();a.add_argument('--check',action='store_true');q=a.parse_args();text=json.dumps(build(),indent=2,sort_keys=True)+'\n';p=HERE/'scope.json'
 if q.check and (not p.exists() or p.read_text()!=text):raise SystemExit('stale scope')
 if not q.check:p.write_text(text)
if __name__=='__main__':main()
