"""在香港路线十个不同里程区间挑选偏航往返点，按整条原始轨迹独立核对距离。"""
import hashlib
from pathlib import Path

import numpy as np

from maps import tracks


def geometry(route):
    route = np.asarray(route,dtype=float)
    middle = (route.min(axis=0)+route.max(axis=0))/2
    return (route-middle)*[111320*np.cos(np.radians(middle[1])),-111320]


def nearest(points,route):
    """逐段正交投影，包括折返、交叉及零长度段，不使用手表的索引。"""
    v = np.diff(route,axis=0)
    w = np.asarray(points)[:,None,:]-route[None,:-1,:]
    t = np.sum(w*v,axis=2)/np.maximum(np.sum(v*v,axis=1),1e-12)
    return np.linalg.norm(w-np.clip(t,0,1)[:,:,None]*v,axis=2).min(axis=1)


def choose(route):
    delta = np.diff(route,axis=0)
    lengths = np.linalg.norm(delta,axis=1)
    midpoint = np.cumsum(lengths)-lengths/2
    total = lengths.sum()
    result = []
    for group in range(10):
        candidates = np.flatnonzero((lengths>=15)&(midpoint>=group*total/10)&
                                    (midpoint<(group+1)*total/10))
        for i in sorted(candidates,key=lambda j:-lengths[j]):
            base = (route[i]+route[i+1])/2
            normal = np.array([-delta[i,1],delta[i,0]])/lengths[i]*(-1)**group
            offsets = np.arange(0,73,3)
            if np.allclose(nearest(base+offsets[:,None]*normal,route),offsets,atol=.01):
                result.append([int(i),round(midpoint[i]),*base.tolist(),*normal.tolist()])
                break
        else:
            raise ValueError(f'区间 {group} 没有独立偏航走廊')
    return result


OFFSETS = (80,100,150,200,225,240,250,280,320,420)


def return_distances(route,sites):
    """偏移较远时，另一条山径可能更近。参考值始终对全线投影。"""
    return [nearest([[x+nx*d,y+ny*d] for d in OFFSETS],route).tolist()
            for _,_,x,y,nx,ny in sites]


def export(path,target):
    if hashlib.sha256(path.read_bytes()).hexdigest()!='a668f55a2fa09d29874fcf240446669654ebf19829b794fc550fa29d4c2158b1':
        raise ValueError('请先运行 make hk 获取固定路线')
    route = geometry(next(tracks(path)))
    sites = choose(route)
    def rows(values):
        return ',\n'.join('['+','.join(map(str,row))+']' for row in values)
    expected = return_distances(route,sites)
    target.write_text('(:test)\nclass TrialSites {\n static function points() { return [\n'+
                      rows(sites)+'\n ]; }\n static function offsets() { return '+str(list(OFFSETS))+
                      '; }\n static function distances() { return [\n'+rows(expected)+'\n ]; }\n}\n')
    for row in sites:
        print('GPX 线段',row[0],'起测里程',row[1],'米')


if __name__=='__main__':
    import sys
    export(Path('build/hk/route.gpx'),Path(sys.argv[1]))
