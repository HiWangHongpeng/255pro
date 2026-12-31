"""复用 12 米全市图，叠加从原始路网重新绘制的 4 米中心城图层。"""
import json
import math
from pathlib import Path
from PIL import Image,ImageDraw
from PIL.ImageColor import getrgb
from tools.beijing import Grid, SIZE, COLORS, WEST, NORTH, read_features, relief
from resource_index import lookup
from bundle import digest

SIDE = 384
OFFSET = 10000
LEFT,TOP = 116.095,40.145
NX,NY = 34,33


class Detail(Grid):
    def __init__(self):
        super().__init__(4)
        self.cols,self.rows = NX,NY

    def point(self,lon,lat):
        return (round((lon-LEFT)*self.sx),round((TOP-lat)*self.sy))

    def includes(self,lon,lat,margin=131):
        x,y = self.point(lon,lat)
        return margin<=x<NX*SIDE-margin and margin<=y<NY*SIDE-margin


def blank(size):
    canvas = Image.new('P',size)
    canvas.putpalette([v for color in COLORS for v in getrgb(color)])
    return canvas


def generate(base,low,out):
    info = json.loads((low/'report.json').read_text())
    pbf = base/'beijing.osm.pbf'
    polygon = base/'beijing.poly'
    if (info['mpp']!=12 or info['dem']['interval_m']!=40 or info['pbf']!=digest(pbf)
            or info['polygon']!=digest(polygon)):
        raise ValueError('全市图或数据来源不一致')
    g = Grid(12)
    city = Detail()
    width,height = g.cols*SIZE,g.rows*SIZE
    cols,rows = math.ceil(width/SIDE),math.ceil(height/SIDE)
    canvas = blank((width,height))
    mask = Image.new('1',canvas.size)
    xy = [tuple(map(float,s.split())) for s in polygon.read_text().splitlines() if len(s.split())==2]
    ImageDraw.Draw(mask).polygon([g.point(*q) for q in xy],1)
    for y in range(g.rows):
        for x in range(g.cols):
            box=(x*SIZE,y*SIZE,(x+1)*SIZE,(y+1)*SIZE)
            if mask.crop(box).getbbox():
                with Image.open(low/'tiles'/f'b{y*g.cols+x}.png') as tile:
                    canvas.paste(tile,box)
    dest=out/'tiles'
    dest.mkdir(parents=True,exist_ok=True)
    resource=['<drawables>']
    entries=[]
    def store(key,tile):
        name=f'b{key}'
        tile.save(dest/(name+'.png'),bits=4)
        entries.append((key,'Rez.Drawables.'+name))
        resource.append(f'<bitmap id="{name}" filename="{name}.png" compress="true" automaticPalette="true" dithering="none"/>')
    for y in range(rows):
        for x in range(cols):
            box=(x*SIDE,y*SIDE,(x+1)*SIDE,(y+1)*SIDE)
            if mask.crop(box).getbbox():
                store(y*cols+x,canvas.crop(box))
    del mask,canvas
    print('全市',len(entries),flush=True)
    if len(entries)+NX*NY>2046 or cols*rows>=OFFSET:
        raise ValueError('位图超限或索引重合')
    canvas=blank((NX*SIDE,NY*SIDE))
    draw=ImageDraw.Draw(canvas)
    ways=read_features(pbf,city)
    for k,lines in ways.items():
        if k==2:
            # 公园之上、水域和道路之下。使用原始 DEM，避免放大低清图。
            data = relief(city,draw,Path('build/cache'),40)
            if data['tiles']!=info['dem']['tiles']:
                raise ValueError('两种比例尺的高程数据不同')
        for line in lines:
            if k<=2 and line[0]==line[-1] and len(line)>3:
                draw.polygon(line,k)
            else:
                draw.line(line,k,width=2 if k>=6 else 1)
    print('城区重绘完成',flush=True)
    for y in range(NY):
        for x in range(NX):
            box=(x*SIDE,y*SIDE,(x+1)*SIDE,(y+1)*SIDE)
            store(OFFSET+y*cols+x,canvas.crop(box))
    resource.append('</drawables>')
    (dest/'bitmaps.xml').write_text('\n'.join(resource))
    code=f'''module Beijing {{
 const WEST={WEST}d;
 const NORTH={NORTH}d;
 const SX={g.sx}d;
 const SY={g.sy}d;
 const COLS={cols};
 const ROWS={rows};
 const SIZE={SIDE};
 const MPP=12;
 const LEFT={LEFT}d;
 const TOP={TOP}d;
 const DETAIL_X={city.sx}d;
 const DETAIL_Y={city.sy}d;
 const WIDTH={NX*SIDE};
 const HEIGHT={NY*SIDE};
 const OFFSET={OFFSET};
'''
    src=out/'generated'
    src.mkdir(exist_ok=True)
    (src/'Beijing.mc').write_text(code+lookup('tile',entries)+'}\n')
    info.pop('pixels')
    info.update(cols=cols,rows=rows,tiles=len(entries),tile_size=SIDE,interior_tiles=len(entries)-NX*NY,
                detail=dict(west=LEFT,north=TOP,east=LEFT+NX*SIDE/city.sx,south=TOP-NY*SIDE/city.sy,
                            cols=NX,rows=NY,mpp=4,tiles=NX*NY,offset=OFFSET))
    (out/'report.json').write_text(json.dumps(info,indent=2)+'\n')
    print('总计',len(entries))


if __name__=='__main__':
    generate(Path('build/beijing'),Path('build/bj'),Path('build/bj-hd'))
