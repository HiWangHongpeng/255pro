"""沿西山路线按 10 米步长抽样，核对完整数字能否落在圆形视野内。"""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path

import numpy as np

from bundle import digest
from maps import compile_map,tracks
from tools.beijing import Grid
from tools.nav_trials import geometry
from tools.west51 import MANIFEST


def inside(left,top,width):
    # 相对表盘中心，检查四角和红白定位点。暂不考虑轨迹、计时和比例尺。
    right,bottom = left+width-1,top+9
    far = max(left**2,right**2)+max(top**2,bottom**2)
    closest = max(left,-right,0)**2+max(top,-bottom,0)**2
    return far<130**2 and closest>7**2


def route_labels(gpx,source,points):
    dem,roads = source/'dem.npz',source/'beijing-route.osm'
    if (digest(dem)!='08cadc391191edd5812b46c336d275f2ec70917bdaa0d5bb40d28dad619657e3'
            or digest(roads)!='ac3ca241f8129b8de2808189dd500e02c7eda4ba815ca5368a2478042ed0d273'):
        raise ValueError('需要西山测试的原始高程与路网')
    (lon,lat,sx,sy),tiles = compile_map(gpx,dem,roads,20,4,1,250)
    # 按 CombinedMap 的矢量覆盖层位置规则估算，实际字号、屏幕遮挡和定位漂移需另查。
    col,row,u,v,_ = np.array([[i,j,*item] for (i,j),item in tiles.labels.items()]).T
    for x,y in points:
        dx = np.trunc(2-(x-lon)*sx+64*col)+u-130
        dy = np.trunc(2-(lat-y)*sy+64*row)+v-130
        yield set(np.flatnonzero((np.abs(dx)<=92)&(dy>=-42)&(dy<=20)&
                                 ((np.abs(dx)>=32)|(np.abs(dy)>=20))).tolist())


def summary(steps,groups):
    counts = Counter()
    seen = set()
    longest = [0,0]
    start = None
    for at,group in zip(steps,groups,strict=True):
        counts[len(group)] += 1
        seen.update(group)
        if group:
            start = None
        else:
            if start is None:
                start = at
            if at-start>longest[1]-longest[0]:
                longest = [start,at]
    return dict(with_label=len(steps)-counts[0],counts=dict(sorted(counts.items())),
                distinct=len(seen),longest_unlabelled_m=[round(float(i),1) for i in longest])


def review(folder,gpx,source=None):
    if digest(gpx)!=json.loads(MANIFEST.read_text())['gpx']:
        raise ValueError('需要西山 51 公里规划样本')
    if digest(folder/'labels.json')!=json.loads((folder/'report.json').read_text())['labels']['index']:
        raise ValueError('标注清单被修改')
    route = np.asarray(next(tracks(gpx)))
    dist = np.r_[0,np.cumsum(np.linalg.norm(np.diff(geometry(route),axis=0),axis=1))]
    steps = np.r_[np.arange(0,dist[-1],10),dist[-1]]
    points = np.stack([np.interp(steps,dist,v) for v in route.T],axis=1)
    g = Grid(4)
    boxes = defaultdict(list)
    for key,_,_,h,l,t,_ in json.loads((folder/'labels.json').read_text())['rows']:
        boxes[key].append((key%g.cols*g.side+l,key//g.cols*g.side+t,len(str(h))*8-2,h))
    groups = []
    for p in points:
        x,y = g.point(*p)
        group = [box for r in range((y-130)//g.side,(y+129)//g.side+1)
                 for c in range((x-130)//g.side,(x+129)//g.side+1)
                 for box in boxes[r*g.cols+c] if inside(box[0]-x,box[1]-y,box[2])]
        groups.append(set(group))
    result = dict(gpx=digest(gpx),length_m=round(float(dist[-1]),1),samples=len(steps),
                  base=summary(steps,groups))
    if source is not None:
        overlay = list(route_labels(gpx,source,points))
        result['route'] = summary(steps,overlay)
        result['either'] = summary(steps,[a|b for a,b in zip(groups,overlay,strict=True)])
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('gpx',type=Path)
    parser.add_argument('--source',type=Path,help='原始西山制图输入，用于比较路线覆盖层')
    print(json.dumps(review(**vars(parser.parse_args())),indent=2))
