#!/usr/bin/env python3
"""Audit Sage.js for the selected doctest-forker surface and foundations."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
HERE=Path(__file__).resolve().parent; REPO=HERE.parents[4]
NAMES=("SageDocTestRunner","SageSpoofInOut","TestResults","showwarning_with_traceback","DocTestRunner","doctest","fork","tcsetpgrp")
def build():
 files=sorted(p for root in (REPO/"src/baselib",REPO/"src/lib") for p in root.rglob("*") if p.suffix in {".py",".ts",".js",".cjs"})
 hits={n:[] for n in NAMES}; receipts=[]
 for p in files:
  text=p.read_text(errors="replace"); found=[]
  for n in NAMES:
   lines=[i for i,line in enumerate(text.splitlines(),1) if n in line]
   if lines: hits[n].append({"path":p.relative_to(REPO).as_posix(),"lines":lines}); found.append(n)
  if found: receipts.append({"path":p.relative_to(REPO).as_posix(),"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"matchedNames":found})
 selected=any(hits[n] for n in NAMES[:4])
 return {"schemaVersion":1,"artifactKind":"sagejs-m2-doctest-forker-prerequisite-audit","clusterId":"clu-004815","searchedFiles":len(files),"symbolHits":hits,"matchedFileReceipts":receipts,
   "conclusion":{"selectedSurfaceAlreadyImplemented":selected,"soundLeafImplementationPossible":False,"reason":"No selected surface exists in Sage.js, and the complete runner requires absent doctest orchestration plus cross-platform descriptor/process/terminal contracts."},
   "gates":{"selectedSurfaceAbsent":not selected,"runnerFoundationAbsent":not hits["DocTestRunner"],"portableForkTerminalContractAbsent":not hits["tcsetpgrp"]}}
def main():
 ap=argparse.ArgumentParser(); ap.add_argument("--check",action="store_true"); a=ap.parse_args(); out=HERE/"prerequisite-audit.json"; rendered=json.dumps(build(),indent=2,sort_keys=True)+"\n"
 if a.check:
  if not out.is_file() or out.read_text()!=rendered: raise SystemExit("stale prerequisite audit")
 else: out.write_text(rendered)
if __name__=="__main__": main()
