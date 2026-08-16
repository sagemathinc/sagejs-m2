#!/usr/bin/env python3
"""Capture pinned Sage 10.9 doctest-forker semantics and resource costs."""
from __future__ import annotations
import argparse, hashlib, inspect, io, json, os, platform, re, resource, statistics, sys, time
from pathlib import Path

SOURCE_SHA="a6fcfedb58c01342b7094728c6a0514b2716947fc2be3427bd40b6b0b45e3829"
PROVIDERS=("cypari2","sage.libs.gap","sage.libs.pari","sage.libs.singular","sage.interfaces.gap","sage.interfaces.maxima","sage.interfaces.singular")

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--source",type=Path,required=True); ap.add_argument("--oracle-output",type=Path,required=True); ap.add_argument("--benchmark-output",type=Path,required=True); args=ap.parse_args()
    raw=args.source.read_bytes(); assert hashlib.sha256(raw).hexdigest()==SOURCE_SHA
    baseline={n for n in sys.modules if n.startswith(PROVIDERS)}
    import sage.doctest.forker as f
    after={n for n in sys.modules if n.startswith(PROVIDERS)}
    methods=["compile_and_execute","report_overtime","report_unexpected_exception","summarize","update_digests","update_results"]
    warning=io.StringIO()
    def emit_warning(): f.showwarning_with_traceback("probe warning",UserWarning,"probe.py",7,file=warning)
    emit_warning()
    tr=f.TestResults(2,5)
    spoof=f.SageSpoofInOut()
    try:
        spoof.start_spoofing(); os.write(1,b"native fd output\n"); spoof.stop_spoofing(); captured=spoof.getvalue()
        spoof.start_spoofing(); spoof.start_spoofing(); os.write(2,b"second pass\n"); spoof.stop_spoofing(); spoof.stop_spoofing(); second=captured.__class__(spoof.getvalue())
    finally: spoof.stop_spoofing()
    cases={"testResults":{"repr":repr(tr),"failed":tr.failed,"attempted":tr.attempted,"tuple":list(tr)},
           "warning":{"startsWithMarker":warning.getvalue().startswith("doctest:warning\n"),"endsWithMessage":warning.getvalue().endswith("UserWarning: probe warning\n")},
           "spoof":{"nativeFdCaptured":captured,"secondCapture":second,"incremental":captured=="native fd output\n" and second=="second pass\n"},
           "runnerSurface":{m:str(inspect.signature(getattr(f.SageDocTestRunner,m))) for m in methods},
           "inheritance":[c.__module__+"."+c.__name__ for c in f.SageDocTestRunner.__mro__]}
    platform_boundary={"osName":os.name,"hasFork":hasattr(os,"fork"),"hasDup2":hasattr(os,"dup2"),"hasTcsetpgrp":hasattr(os,"tcsetpgrp"),
      "sourceTokens":{name:bool(re.search(pattern,raw.decode())) for name,pattern in {
        "os.fork":r"os\.fork\s*\(","os.kill":r"os\.kill\s*\(","os.tcsetpgrp":r"os\.tcsetpgrp\s*\(",
        "signal.SIGCHLD":r"signal\.SIGCHLD","os.dup2":r"os\.dup2\s*\("}.items()},
      "qualification":"These POSIX process, signal, descriptor, and terminal boundaries are observable contracts. Native Windows lacks several required primitives; Linux observations are not Windows receipts."}
    oracle={"schemaVersion":1,"artifactKind":"sagejs-m2-doctest-forker-sage-10.9-oracle","clusterId":"clu-004815",
      "runtime":{"sageVersion":__import__("sage.env",fromlist=["SAGE_VERSION"]).SAGE_VERSION,"python":platform.python_version(),"platform":platform.platform()},
      "source":{"path":str(args.source),"bytes":len(raw),"lines":len(raw.splitlines()),"sha256":SOURCE_SHA},"cases":cases,
      "providerBoundary":{"modulesAtStart":sorted(baseline),"modulesLoadedByImport":sorted(after-baseline),"qualification":"Loaded-module delta around the selected import is supporting evidence only; it is not an ELF-call claim."},
      "platformBoundary":platform_boundary,"gates":{"sage109":__import__("sage.env",fromlist=["SAGE_VERSION"]).SAGE_VERSION=="10.9","sourceBound":True,"selectedCases":len(cases)==5,"nativeDescriptorCapture":cases["spoof"]["incremental"]}}
    samples=[]
    for _ in range(2):
      s=f.SageSpoofInOut(); s.start_spoofing(); os.write(1,b"x\n"); s.stop_spoofing(); s.getvalue()
    for _ in range(9):
      start=time.perf_counter_ns(); s=f.SageSpoofInOut(); s.start_spoofing(); os.write(1,b"x\n"); s.stop_spoofing(); assert s.getvalue()=="x\n"; samples.append(time.perf_counter_ns()-start)
    bench={"schemaVersion":1,"artifactKind":"sagejs-m2-doctest-forker-sage-10.9-benchmark","clusterId":"clu-004815","policy":{"warmups":2,"samples":9,"operation":"construct, descriptor-spoof, native write, restore, incremental read"},"samplesNanoseconds":samples,"medianNanoseconds":int(statistics.median(samples)),"maxRssKiB":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"host":{"hostname":platform.node(),"platform":platform.platform(),"logicalCpuCount":os.cpu_count()}}
    args.oracle_output.write_text(json.dumps(oracle,indent=2,sort_keys=True)+"\n"); args.benchmark_output.write_text(json.dumps(bench,indent=2,sort_keys=True)+"\n")
if __name__=="__main__": main()
