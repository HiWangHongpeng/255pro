"""把西山路线与沿线北京图块封入可离线使用的爬坡预览页。"""
import argparse
import json
from pathlib import Path
import tempfile

import numpy as np

from bundle import digest
from climbs import analyze,export_climbs,heights,resample
from maps import tracks
from tools.beijing import Grid
from tools.beijing_viewer import build
from tools.combined_build import compatible,coverage
from tools.nav_trials import geometry
from tools.west51 import MANIFEST


def profile(gpx,dem,meta):
    if digest(gpx)!=meta['gpx'] or meta['gpx']!=json.loads(MANIFEST.read_text())['gpx']:
        raise ValueError('仅可嵌入固定的西山 GPX')
    line=next(tracks(gpx))
    distances=np.r_[0,np.cumsum(np.linalg.norm(np.diff(geometry(line),axis=0),axis=1))]
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)/'tiles'
        folder.mkdir()
        export_climbs(folder,dem,line,distances)
        if json.loads((folder.parent/'climbs.json').read_text())!=meta['elevation']:
            raise ValueError('高程与安装包不符')
    x,lon,lat=resample(line,distances)
    h,remaining,grade,hills=analyze(x,heights(dem,lon,lat))
    return dict(points=line,length=round(distances[-1]),hills=hills,
                samples=np.rint(np.stack([h,remaining,grade],axis=1)).astype(int).tolist())


def preview(base,gpx,dem,report,out):
    meta=json.loads(report.read_text())
    info=json.loads((base/'report.json').read_text())
    compatible(info,meta)
    if info['resource_sha256']!=meta['basemap']['resource_sha256']:
        raise ValueError('地图与安装包不符')
    keys=coverage(base,meta['bounds'])
    cols=Grid(4).cols
    keep={k+i+j*cols for k in keys for i in range(-1,2) for j in range(-1,2)}
    build(base,out,course=profile(gpx,dem,meta),keep=keep)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('base','gpx','dem','report','out'):
        p.add_argument(key,type=Path)
    preview(**vars(p.parse_args()))
