"""逐像素复核北京 20 米版与同源 40 米版。统计保留下来的可见图形。"""
from collections import Counter
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from tools.beijing_resources import check


def changes(before,after):
    if before.shape!=after.shape:
        raise ValueError('图块形状不一致')
    # 索引 0 和 1 是黑底、公园，3 和 8 是普通、加亮等高线。
    # 旧等高线仅允许加亮。水系及每种道路必须原位且类型不变。
    diff=before!=after
    old=before[diff]
    new=after[diff]
    if not np.all(((old==0)|(old==1)|(old==3))&((new==3)|(new==8))):
        raise ValueError('道路、水系或原有等高线被改动')
    return Counter(add_on_black=int((old==0).sum()),add_on_park=int((old==1).sum()),
                   highlighted=int((old==3).sum()),changed=int(diff.any()))


def review(before,after):
    a,b=[json.loads((p/'report.json').read_text()) for p in (before,after)]
    if (a['dem']['interval_m']!=40 or b['dem']['interval_m']!=20
            or a['dem']['tiles']!=b['dem']['tiles'] or a['mpp']!=4
            or any(a[key]!=b[key] for key in ('pbf','polygon','mpp','cols','rows','tile_size','features'))
            or 'detail' in a or 'detail' in b):
        raise ValueError('需要同一批高程、路网和网格的 40 米与 20 米地图')
    sources=[check(directory,info) for directory,info in ((before,a),(after,b))]
    def names(path):
        return {item.get('filename') for item in ET.parse(path/'tiles/bitmaps.xml').getroot()}
    files=names(before)
    if files!=names(after):
        raise ValueError('覆盖范围不一致')
    totals=Counter()
    histogram=np.zeros((2,9),dtype=np.int64)
    for name in sorted(files):
        images=[]
        for i,path in enumerate((before,after)):
            with Image.open(path/'tiles'/name) as im:
                histogram[i]+=im.histogram()[:9]
                images.append(np.asarray(im))
        totals.update(changes(*images))
    for count,report in zip(histogram,(a,b)):
        if {str(i):int(n) for i,n in enumerate(count) if n}!=report['pixels']:
            raise ValueError('颜色统计与制图报告不一致')
    return dict(tiles=len(files),resources=sources,road_pixels=int(sum(histogram[0,4:8])),
                water_pixels=int(histogram[0,2]),old_contours=int(histogram[0,3]),
                new_contours=int(histogram[1,3]+histogram[1,8]),index_pixels=int(histogram[1,8]),**totals)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before',type=Path)
    parser.add_argument('after',type=Path)
    args=parser.parse_args()
    print(json.dumps(review(args.before,args.after),indent=2))
