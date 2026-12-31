"""在固定路线十个不同里程区间挑选偏航往返点，按整条原始轨迹独立核对距离。"""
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


# 同一香港 GPX 上空间接近但里程相差很大的位置，单位为米。
JUMPS = ((375,51320),(14815,17420),(17340,14900),(51315,390))


def jumps(route):
    distance = np.r_[0,np.cumsum(np.linalg.norm(np.diff(route,axis=0),axis=1))]
    if max(max(pair) for pair in JUMPS)>distance[-1]:
        raise ValueError('路线短于漂移测试位置')
    samples = []
    for start,other in JUMPS:
        points = np.stack([np.interp([start,other,start+2],distance,col) for col in route.T],axis=1)
        samples.append([start,other,*points.ravel().tolist()])
    return samples


def shortcut(route):
    """从去程 375 米处抄近路，在回程第 51,220 米起每次前进两米。"""
    distance = np.r_[0,np.cumsum(np.linalg.norm(np.diff(route,axis=0),axis=1))]
    along = np.r_[375,np.arange(51220,51271,2)]
    if distance[-1]<along[-1]:
        raise ValueError('路线短于捷径测试位置')
    points = np.stack([np.interp(along,distance,c) for c in route.T],axis=1)
    if (np.linalg.norm(points[1:]-points[0],axis=1).min()<=80 or
            np.linalg.norm(points[-1]-points[1])<40):
        raise ValueError('回程测试段离旧点过近或折返')
    return np.column_stack((along,points)).tolist()


def export(path,target,*,west=False):
    if west:
        import json
        manifest=json.loads(Path(__file__).with_name('west51.json').read_text())
        if hashlib.sha256(path.read_bytes()).hexdigest()!=manifest['gpx']:
            raise ValueError('仅支持已核对的西山 51 公里路线')
    elif hashlib.sha256(path.read_bytes()).hexdigest()!='a668f55a2fa09d29874fcf240446669654ebf19829b794fc550fa29d4c2158b1':
        raise ValueError('请先运行 make hk 获取固定路线')
    route = geometry(next(tracks(path)))
    sites = choose(route)
    def rows(values):
        return ',\n'.join('['+','.join(map(str,row))+']' for row in values)
    expected = return_distances(route,sites)
    def method(name,data):
        return ' static function '+name+'() { return [\n'+rows(data)+'\n ]; }\n'
    code='(:test)\nclass TrialSites {\n'+method('points',sites)
    if not west:
        code+=method('shortcut',shortcut(route))+method('jumps',jumps(route))
    code+=' static function offsets() { return '+str(list(OFFSETS))+'; }\n'
    target.write_text(code+method('distances',expected)+'}\n')
    for row in sites:
        print('GPX 线段',row[0],'起测里程',row[1],'米')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--west',action='store_true')
    args=parser.parse_args()
    export(Path('build/west.gpx' if args.west else 'build/hk/route.gpx'),args.output,west=args.west)
