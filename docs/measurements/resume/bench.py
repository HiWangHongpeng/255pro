"""Linux 下分别比较两种 FIT 读取方式。请从项目根目录运行。"""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from tools import activity_fit

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('mode',choices=('full','compact'))
parser.add_argument('activity',type=Path)
args = parser.parse_args()
if args.mode=='full':
    original = activity_fit.read_activity
    activity_fit.read_activity = lambda path, **kwargs: original(path)
start = time.monotonic()
result = activity_fit.inspect(args.activity)
elapsed = time.monotonic() - start
report = json.dumps(result,indent=2).encode()
print(json.dumps(dict(mode=args.mode,elapsed_s=round(elapsed,3),
                      peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      report_sha256=hashlib.sha256(report).hexdigest())))
