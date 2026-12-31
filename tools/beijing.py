"""北京全市离线底图，独立于单条 GPX 的路线包。运行 python -m tools.beijing。"""
from collections import Counter
from pathlib import Path
import argparse
import json
import math

from PIL import Image,ImageDraw
import numpy as np

from bundle import digest
from resource_index import lookup

# 使用经纬度等距近似，约定经度在前。裁剪框比北京提取边界多留一圈。
WEST,NORTH = 115.38,41.10
EAST,SOUTH = 117.55,39.40
SIZE = 256
COLORS = ['#000000','#005500','#0055aa','#aa5500','#00aa55','#aaaaaa','#ffffff','#ffaa00']
DATA = 'https://download.geofabrik.de/asia/china/beijing'
ROADS = {
    4: {'footway','path','steps','cycleway','bridleway','track'},
    5: {'residential','living_street','unclassified','pedestrian','service'},
    6: {'secondary','secondary_link','tertiary','tertiary_link'},
    7: {'primary','primary_link','motorway','motorway_link','trunk','trunk_link'},
}


def layer(tags):
    kind = tags.get('highway')
    if kind:
        if tags.get('access') in ('private','no') or tags.get('service') in ('parking_aisle','driveway'):
            return None
        return next((k for k,v in ROADS.items() if kind in v),None)
    if tags.get('waterway') in ('river','canal','stream') or tags.get('natural')=='water':
        return 2
    if tags.get('leisure') in ('park','garden','nature_reserve'):
        return 1
    return None


class Grid:
    def __init__(self,mpp):
        self.mpp = mpp
        self.sy = 111320/mpp
        self.sx = self.sy*math.cos(math.radians(40.25))
        self.cols = math.ceil((EAST-WEST)*self.sx/SIZE)
        self.rows = math.ceil((NORTH-SOUTH)*self.sy/SIZE)

    def point(self,lon,lat):
        return (round((lon-WEST)*self.sx),round((NORTH-lat)*self.sy))


def read_features(path,grid):
    import osmium
    lookup_road = {k:[] for k in (1,2,4,5,6,7)}
    class Ways(osmium.SimpleHandler):
        def way(self,w):
            k = layer(w.tags)
            if not k or len(w.nodes)<2:
                return
            points = []
            for node in w.nodes:
                p = grid.point(node.lon,node.lat)
                if not points or points[-1]!=p:
                    points.append(p)
            if len(points)>1:
                lookup_road[k].append(points)

    Ways().apply_file(str(path),locations=True)
    return lookup_road


def relief(grid,draw,cache,interval):
    from prepare import mosaic
    import contourpy
    z,area,files = mosaic((WEST,SOUTH,EAST,NORTH),cache,True)
    if not np.isfinite(z).all():
        raise ValueError('发现无效高程')
    x0,y0 = grid.point(area[0],area[3])
    x1,y1 = grid.point(area[2],area[1])
    rows,cols = z.shape
    count = 0
    # 分区计算，避免对全部高程网格重复扫描每一级等高线。
    for j in range(0,rows-1,512):
        for i in range(0,cols-1,512):
            piece = z[j:j+513,i:i+513]
            g = contourpy.contour_generator(x=np.linspace(x0,x1,cols)[i:i+513],
                                            y=np.linspace(y0,y1,rows)[j:j+513],z=piece)
            for h in range(max(1,math.ceil(piece.min()/interval))*interval,int(piece.max())+1,interval):
                for line in g.lines(h):
                    if len(line)>=2:
                        draw.line(line.ravel().tolist(),3)
                        count += 1
    return dict(fragments=count,interval_m=interval,tiles={f.name:digest(f) for f in files})


def generate(base,cache,mpp,interval,out):
    grid = Grid(mpp)
    poly = base/'beijing.poly'
    xy = [tuple(map(float,s.split())) for s in poly.read_text().splitlines() if len(s.split())==2]
    if not xy or any(not(WEST<x<EAST and SOUTH<y<NORTH) for x,y in xy):
        raise ValueError('提取边界超出地图')
    dim = (grid.cols*SIZE,grid.rows*SIZE)
    # 在全图上绘制后再切割，分块边缘共享同一地理基准。
    canvas = Image.new('P',dim)
    from PIL.ImageColor import getrgb
    canvas.putpalette([v for color in COLORS for v in getrgb(color)])
    draw = ImageDraw.Draw(canvas)
    info = dict(mpp=mpp,cols=grid.cols,rows=grid.rows,west=WEST,north=NORTH,
                south=SOUTH,east=EAST,tile_size=SIZE,palette=COLORS)
    print('计算北京等高线',dim,flush=True)
    info['dem'] = relief(grid,draw,cache,interval)
    print('读取北京 OSM',flush=True)
    pbf = base/'beijing.osm.pbf'
    ways = read_features(pbf,grid)
    info['features'] = {k:len(lines) for k,lines in ways.items()}
    for k,lines in ways.items():
        for line in lines:
            if k<=2 and line[0]==line[-1] and len(line)>3:
                draw.polygon(line,k)
            else:
                draw.line(line,k,width=2 if k==7 else 1)
    del ways
    print('切割分块',info['features'],flush=True)
    mask = Image.new('1',dim)
    ImageDraw.Draw(mask).polygon([grid.point(*p) for p in xy],1)
    resources = out/'tiles'
    resources.mkdir(parents=True,exist_ok=True)
    index = []
    bitmaps = ['<drawables>']
    pixel_counts = Counter()
    # 按提取多边形选取相交瓦片，FR255 最多支持 2047 个位图资源，另为图标预留一个。
    inside = set()
    for y in range(grid.rows):
        for x in range(grid.cols):
            box = (x*SIZE,y*SIZE,(x+1)*SIZE,(y+1)*SIZE)
            if mask.crop(box).getbbox():
                inside.add((x,y))
    if len(inside)>2046:
        raise ValueError('超出 FR255 位图数量限制，请增大每像素米数')
    for y in range(grid.rows):
        for x in range(grid.cols):
            if (x,y) not in inside:
                continue
            tile = canvas.crop((x*SIZE,y*SIZE,(x+1)*SIZE,(y+1)*SIZE))
            for count,color in tile.getcolors():
                pixel_counts[color] += count
            key = y*grid.cols+x
            name = f'b{key}'
            tile.save(resources/(name+'.png'),bits=4)
            index.append((key,'Rez.Drawables.'+name))
            bitmaps.append(f'<bitmap id="{name}" filename="{name}.png" compress="true" automaticPalette="true" dithering="none"/>')
    bitmaps.append('</drawables>')
    (resources/'bitmaps.xml').write_text('\n'.join(bitmaps))
    src = out/'generated'
    src.mkdir(exist_ok=True)
    code = f'''module Beijing {{
 const WEST={WEST}d;
 const NORTH={NORTH}d;
 const SX={grid.sx}d;
 const SY={grid.sy}d;
 const COLS={grid.cols};
 const ROWS={grid.rows};
 const SIZE={SIZE};
 const MPP={mpp};
 const LEFT=0.0d;
 const TOP=0.0d;
 const DETAIL_X=0.0d;
 const DETAIL_Y=0.0d;
 const WIDTH=0;
 const HEIGHT=0;
 const OFFSET=0;
'''
    (src/'Beijing.mc').write_text(code+lookup('tile',index)+'}\n')
    info.update(tiles=len(index),interior_tiles=len(inside),pixels=dict(pixel_counts),
                pbf=digest(pbf),polygon=digest(poly),source=DATA+'-latest.osm.pbf')
    (out/'report.json').write_text(json.dumps(info,indent=2)+'\n')
    print('瓦片数',len(index),pixel_counts)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mpp',type=int,choices=(10,12,16,20,24),default=12)
    p.add_argument('--interval',type=int,choices=(40,80,120,160),default=40)
    p.add_argument('--base',type=Path,default=Path('build/beijing'))
    p.add_argument('--output',type=Path,default=Path('build/bj'))
    args = p.parse_args()
    generate(args.base,Path('build/cache'),args.mpp,args.interval,args.output)
