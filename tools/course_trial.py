"""用香港环线的合成 FIT 验证顺序抽查，完整、反向和中段缺测三组都保留首末点。"""
import argparse
import json
from pathlib import Path

import numpy as np

from bundle import digest
from tools.activity_fit import reference_points
from tools.ahead_trial import reference
from tools.course_check import check,assess
from tools.heart_replay import write_fixture


def review(source,folder):
    route,_,distance = reference(source)
    d = np.linspace(0,distance[-1],36001)
    lon,lat = (np.interp(d,distance,col) for col in route.T)
    path = folder/'synthetic.fit'
    write_fixture(list(zip(lon,lat,np.full(len(d),200))),path,distances=d.tolist())
    full = check(source,path)
    # 两个反例只改变定位序列，不修改、修复或补写任何 FIT 文件。
    points = reference_points(source)
    samples = list(zip(lat.tolist(),lon.tolist()))
    missing = [(s,p) for s,p in enumerate(samples) if not 15000<=s<18000]
    results = dict(full_fit=full,reverse=assess(points,list(enumerate(reversed(samples)))),
                   missing=assess(points,missing))
    if full['issues'] or not results['reverse']['issues'] or not results['missing']['issues']:
        raise ValueError('环线顺序抽查结果与输入不符')
    for name,row in results.items():
        row['max_matched_offset_m'] = max(p['offset_m'] for p in row.pop('matched'))
    return dict(course=digest(source),synthetic=digest(path),results=results)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,help='存放合成文件的新目录')
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    args = parser.parse_args()
    args.folder.mkdir(parents=True)
    print(json.dumps(review(args.source,args.folder),ensure_ascii=False,indent=2))
