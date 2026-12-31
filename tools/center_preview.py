"""打包二米中心城及周边的四米图，手机离线拖动与边缘切换演示。"""
from base64 import b64encode
import argparse
import json
from pathlib import Path

from bundle import digest
from maps import tracks
from tools.beijing import Grid
from tools.beijing_center import Center
from tools.beijing_hd import OFFSET
from tools.beijing_resources import check
from tools.beijing_trial import SITES,simulated_pixel
from tools.center_review import levels
from tools.center_trial import SECONDS


def build(city,out):
    data = json.loads((city/'report.json').read_text())
    inner,outer = Center(),Grid(4)
    if data.get('detail')!=inner.description() or check(city)!=data['resource_sha256']:
        raise ValueError('需要经过复核的中心城版本')
    gpx = city/'center-run/map.gpx'
    route = list(next(tracks(gpx)))[:SECONDS+1]
    values = [(*pt,mpp,*simulated_pixel(inner if mpp==2 else outer,*pt))
              for pt,mpp in zip(route,levels(route,True),strict=True)]
    if len(route)!=SECONDS+1 or [i for i,v in enumerate(values) if i and v[2]!=values[i-1][2]]!=[45,160]:
        raise ValueError('需先生成中心城切图回放样本')
    sites = [SITES[i] for i in (0,1,2,17)]
    sites += [('北部步道',*route[0]),('四块交界',inner.west+5*inner.side/inner.sx,
                                       inner.north-4*inner.side/inner.sy)]
    info = dict(sites=sites,gpx=digest(gpx),route=values,signature=data['resource_sha256'],
                west=data['west'],north=data['north'],sx=outer.sx,sy=outer.sy,cols=outer.cols,
                side=outer.side,offset=OFFSET,detail=inner.description())
    keys = {OFFSET+j*outer.cols+i for i in range(inner.cols) for j in range(inner.rows)}
    x0,y0 = outer.point(inner.west,inner.north)
    x1,y1 = outer.point(info['detail']['east'],info['detail']['south'])
    for j in range(y0//outer.side-1,y1//outer.side+2):
        for i in range(x0//outer.side-1,x1//outer.side+2):
            keys.add(j*outer.cols+i)
    template = Path(__file__).with_suffix('.html').read_text()
    start,end = template.replace('/*DATA*/',json.dumps(info,ensure_ascii=False)).split('<!--TILES-->')
    with out.open('w',encoding='utf-8') as f:
        f.write(start)
        for key in sorted(keys):
            png = (city/f'tiles/b{key}.png').read_bytes()
            f.write(f'<script type="text/plain" id="b{key}">'+b64encode(png).decode()+'</script>\n')
        f.write(end)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('city',type=Path)
    parser.add_argument('path',type=Path)
    opts = parser.parse_args()
    build(opts.city,opts.path)
