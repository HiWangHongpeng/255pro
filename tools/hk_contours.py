"""对照同路线的两个安装包，用地政总署 5 米 DTM 独立复核标注锚点。"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from bundle import digest,verify_archive
from maps import compile_map,tracks
from tools.nav_trials import geometry,nearest
from prepare import mosaic
from tools.hk_terrain import BASE,package_check,terrain


def anchors(meta,gpx,cache):
    """只使用安装包列出的同一批原料重建坐标。"""
    from climbs import heights
    from tools.check_corridor import label_stats
    interval=meta['interval_m']
    z,box,files=mosaic(meta['bounds'],cache,True)
    osm,=[p for p in cache.glob('*.osm') if p.name in meta['inputs']]
    if {p.name:digest(p) for p in files+[osm]}!=meta['inputs']:
        raise ValueError('路线缓存与安装包来源不一致')
    with TemporaryDirectory() as dest:
        dem=Path(dest)/'area.npz'
        np.savez(dem,z=z,bounds=box)
        params,tiles=compile_map(gpx,dem,osm,interval,4,1,meta['corridor_m'])
        lon,lat,sx,sy=params
        labels={(row*10000+col):((h+500)<<12)|(v<<6)|u
                for (col,row),(u,v,h) in tiles.labels.items()}
        stats=label_stats(dict(LON=lon,LAT=lat,SX=sx,SY=sy),labels,dem)
        if (not labels or len(labels)!=meta['contour_labels'] or len(tiles)!=meta['tiles']
                or sum(map(len,tiles.values()))!=meta['segments'] or stats!=meta['coverage']['label_dem_delta']):
            raise ValueError('无法复现标注或图层')
        points=[]
        for (col,row),(u,v,h) in tiles.labels.items():
            if h%interval:
                raise ValueError('标注未落在指定高程级别')
            points.append((lon+(64*col+u-128)/sx,lat-(64*row+v-128)/sy,h))
        pts=np.array(points)
        return pts,heights(dem,pts[:,0],pts[:,1])


def errors(z,reference):
    if (not len(z) or z.shape!=reference.shape or not np.isfinite(reference).all()
            or not np.isfinite(z).all() or not np.any(reference)):
        raise ValueError('标注或参考值异常')
    delta=z-reference
    absolute=np.abs(delta)
    def m(value):
        return round(float(value),2)
    return dict(labels=len(z),zero_reference=int(sum(reference==0)),mean_signed_m=m(delta.mean()),
                median_abs_m=m(np.median(absolute)),p95_abs_m=m(np.quantile(absolute,.95,method='inverted_cdf')),
                max_abs_m=m(absolute.max()),above_10m=int(sum(absolute>10)),above_20m=int(sum(absolute>20)))


def evaluate(old,new,gpx,cache,folder):
    a,b=[verify_archive(p,gpx) for p in (old,new)]
    if ((a['interval_m'],b['interval_m'])!=(40,20)
            or any(a[k]!=b[k] for k in ('bounds','inputs','scale_m','corridor_m','elevation','gpx'))):
        raise ValueError('需要同一路线、走廊、高程与路网的 40 米及 20 米包')
    hills=package_check(folder,new,gpx,True)
    (first,_),(second,skadi)=[anchors(row,gpx,cache) for row in (a,b)]
    x,y,h=np.concatenate([first,second]).T
    reference=terrain(folder,x,y)
    n=len(first)
    route=np.array(next(tracks(gpx)))
    middle=(route.min(axis=0)+route.max(axis=0))/2
    scale=[111320*np.cos(np.radians(middle[1])),-111320]
    distance=nearest((second[:,:2]-middle)*scale,geometry(route))
    inside=distance<=b['corridor_m']
    # 保留参考值为零的样本。按上一版、当前版、加密级别及真实走廊分别列出。
    rows=[dict(lon=round(lon,8),lat=round(lat,8),label_m=int(level),
               skadi_m=round(raw,2),landsd_m=round(ref,2),distance_m=round(dist,2))
          for (lon,lat,level),raw,ref,dist in zip(second,skadi,reference[n:],distance,strict=True)
          if abs(level-ref)>20]
    mid=second[:,2]%40!=0
    return dict(gpx=a['gpx'],old_archive=digest(old),climbs=hills,
                outliers=rows,inside=errors(h[n:][inside],reference[n:][inside]) if inside.any() else None,
                original=errors(h[:n],reference[:n]),fine=errors(h[n:],reference[n:]),
                intermediate=errors(h[n:][mid],reference[n:][mid]) if mid.any() else None)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('old','new','gpx','output'):
        p.add_argument(name,type=Path)
    p.add_argument('--cache',type=Path,default=Path('build/cache'))
    p.add_argument('--folder',type=Path,default=BASE)
    args=p.parse_args()
    output=args.output
    del args.output
    result=evaluate(**vars(args))
    output.write_text(json.dumps(result,indent=2)+'\n')
