"""将打包报告里的手表剩余爬升值与独立核验的四个参考值比较。"""
import argparse
import csv
import json
import math
from pathlib import Path
import re


def compare(report,row):
    digest = report['gpx']
    if not re.fullmatch('[a-f0-9]{64}',digest) or digest!=row['gpx_sha256']:
        raise ValueError('参考表与报告中的 GPX 散列不符')
    if not row['reference'].strip():
        raise ValueError('缺少参考高程来源')
    elevation = report['elevation']
    estimates = elevation['quarter_remaining_m']
    if len(estimates)!=4 or not all(type(v) is int and v>=0 for v in estimates):
        raise ValueError('报告缺少四个剩余爬升值')
    refs = [float(row[f'remaining_{pct}_m']) for pct in (0,25,50,75)]
    for series in (refs,estimates):
        if any(not math.isfinite(v) or v<0 for v in series) or any(a<b for a,b in zip(series,series[1:])):
            raise ValueError('剩余爬升须为非负且沿途不增加')
    checks = []
    for i,(value,ref) in enumerate(zip(estimates,refs)):
        limit = max(30,ref*.1)
        checks.append(dict(percent=i*25,estimate_m=value,reference_m=ref,
                           error_m=round(abs(value-ref),3),limit_m=round(limit,3),
                           within=abs(value-ref)<=limit))
    return dict(gpx=digest,reference=row['reference'],low_relief=elevation['low_relief'],
                within_all=all(c['within'] for c in checks),checks=checks)


def evaluate(reports,rows):
    refs = {row['gpx_sha256']:row for row in rows}
    if len(refs)!=len(rows) or len(reports)!=len(refs) or {r['gpx'] for r in reports}!=set(refs):
        raise ValueError('每份报告须唯一对应一行参考值')
    return [compare(r,refs[r['gpx']]) for r in reports]


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference',type=Path)
    parser.add_argument('reports',nargs='+',type=Path)
    args = parser.parse_args()
    with args.reference.open(encoding='utf-8-sig',newline='') as src:
        rows = list(csv.DictReader(src))
    outcome = evaluate([json.loads(p.read_text(encoding='utf8')) for p in args.reports],rows)
    print(json.dumps(outcome,ensure_ascii=False,indent=2))
    problems = []
    if len(outcome)<3:
        problems.append('路线不足三条')
    for result in outcome:
        name = result['gpx'][:12]
        failed = [str(c['percent'])+'%' for c in result['checks'] if not c['within']]
        if failed:
            problems.append(name+' 剩余爬升超差位置 '+', '.join(failed))
        if result['low_relief']:
            problems.append(name+' 低起伏路线，手表未显示累计值')
    if problems:
        parser.exit(1,'\n'.join(problems)+'\n')
