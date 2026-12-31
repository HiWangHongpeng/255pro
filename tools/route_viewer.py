"""把已生成的路线预览与同一份 DEM 的爬坡计划合成离线单页。包含位置信息。"""
import argparse
from base64 import b64encode
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from bundle import digest,verify_archive
from climbs import resample,heights,analyze
from maps import tracks,cells
from prepare import mosaic
from tools.nav_trials import geometry


def data(folder,gpx):
    report=verify_archive(folder/'FR255-Pro.zip',gpx)
    preview=folder/'preview.png'
    if digest(preview)!=report['attachments']['preview.png']:
        raise ValueError('预览图与归档不符')
    route=next(tracks(gpx))
    xy=geometry(route)
    distances=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy,axis=0),axis=1))]
    x,lon,lat=resample(route,distances)
    z,bounds,files=mosaic(report['bounds'],Path('build/cache'),True)
    if any(digest(f)!=report['inputs'].get(f.name) for f in files):
        raise ValueError('DEM 与生成安装包时不同')
    stream=BytesIO()
    np.savez(stream,z=z,bounds=bounds)
    stream.seek(0)
    h,up,grade,_=analyze(x,heights(stream,lon,lat))
    elevation=report['elevation']
    if len(x)!=elevation['sample_count'] or round(up[0])!=elevation['ascent_m']:
        raise ValueError('海拔剖面与打包记录不一致')
    px=128+xy/report['scale_m']
    pad=report['corridor_m']*1.01/report['scale_m']
    grid=np.array(list({p for a,b in zip(px,px[1:]) for p in cells(a,b,pad)}))
    size=(np.ptp(grid,axis=0)+1)*64
    scale=min(1,2048/max(size))
    with Image.open(preview) as image:
        if image.size!=tuple(np.rint(size*scale).astype(int)+4) or len(grid)!=report['tiles']:
            raise ValueError('预览尺寸或网格与报告不符')
    coords=2+(px-grid.min(axis=0)*64)*scale
    samples=np.column_stack((x,h,up,grade,*(np.interp(x,distances,col) for col in coords.T)))
    return dict(samples=np.rint(samples).astype(int).tolist(),elevation=elevation,
                tiles=len(grid),corridor=report['corridor_m'],scale=float(scale),
                preview=b64encode(preview.read_bytes()).decode())


def page(routes,dest,credit=""):
    # 名称只进入 JSON，渲染时通过 textContent 设置。避免脚本闭合和 HTML 注入。
    payload=json.dumps(routes,separators=(',',':')).replace('<',r'\u003c')
    source=Path(__file__).with_name('route_viewer.html').read_text(encoding='utf-8')
    from html import escape
    source=source.replace('/*DATA*/[]',payload)
    dest.write_text(source.replace('<!--CREDIT-->',escape(credit)),encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--credit',default='',help='补充路线来源及署名')
    parser.add_argument('--route',action='append',nargs=3,required=True,metavar=('名称','构建目录','GPX'))
    args=parser.parse_args()
    page([dict(name=title,**data(Path(folder),Path(gpx))) for title,folder,gpx in args.route],args.out,args.credit)
