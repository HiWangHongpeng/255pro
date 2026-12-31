"""北京四米标注底图上叠加二米中心城。外层保留全部原始位图。"""
import json
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from PIL import Image,ImageDraw
from PIL.ImageColor import getrgb

from bundle import digest
from tools.beijing import Grid,palette_for,paint,read_features,relief
from tools.beijing_hd import OFFSET
from tools.beijing_resources import module,check


class Center(Grid):
    def __init__(self):
        super().__init__(2)
        self.cols,self.rows,self.side = 11,9,768
        self.west = 116.3975-self.cols*self.side/2/self.sx
        self.north = 39.916+self.rows*self.side/2/self.sy

    def point(self,lon,lat):
        return round((lon-self.west)*self.sx),round((self.north-lat)*self.sy)

    def includes(self,lon,lat,margin=155):
        x,y = self.point(lon,lat)
        return margin<=x<self.cols*self.side-margin and margin<=y<self.rows*self.side-margin

    def description(self):
        return dict(west=self.west,north=self.north,east=self.west+self.cols*self.side/self.sx,
                    south=self.north-self.rows*self.side/self.sy,cols=self.cols,rows=self.rows,
                    mpp=self.mpp,tiles=self.cols*self.rows,offset=OFFSET)


def generate(base,cache,source,out):
    info = json.loads((source/'report.json').read_text())
    pbf = base/'beijing.osm.pbf'
    if (info['mpp']!=4 or 'detail' in info or info['dem']['interval_m']!=20
            or info['pbf']!=digest(pbf) or info['polygon']!=digest(base/'beijing.poly')
            or info['labels']['index']!=digest(source/'labels.json')):
        raise ValueError('需要同源的北京全市四米海拔标注版')
    city = Center()
    grid = Grid(4)
    if info['tiles']+city.cols*city.rows>2046:
        raise ValueError('中心城与全市图超出 FR255 位图限制')
    info['outer_sha256'] = check(source,info)
    del info['resource_sha256']
    print('重新投影中心城路网',flush=True)
    ways = read_features(pbf,city)
    canvas = Image.new('P',(city.cols*city.side,city.rows*city.side))
    canvas.putpalette([v for color in palette_for(20) for v in getrgb(color)])
    draw = ImageDraw.Draw(canvas)
    def render():
        data = relief(city,draw,cache,20)
        if data['tiles']!=info['dem']['tiles']:
            raise ValueError('内外层高程来源不同')
    paint(draw,ways,render,20)
    dest = out/'tiles'
    dest.mkdir(parents=True,exist_ok=False)
    resources = ET.parse(source/'tiles/bitmaps.xml').getroot()
    for item in resources:
        shutil.copyfile(source/'tiles'/item.attrib['filename'],dest/item.attrib['filename'])
    for y in range(city.rows):
        for x in range(city.cols):
            name = 'b'+str(OFFSET+grid.cols*y+x)
            tile = canvas.crop((x*city.side,y*city.side,(x+1)*city.side,(y+1)*city.side))
            tile.save(dest/(name+'.png'),bits=4)
            ET.SubElement(resources,'bitmap',id=name,filename=name+'.png',compress='true',
                          automaticPalette='true',dithering='none')
    ET.indent(resources)
    ET.ElementTree(resources).write(dest/'bitmaps.xml',encoding='utf-8')
    keys = [int(item.attrib['id'][1:]) for item in resources]
    (out/'generated').mkdir()
    text = module(grid,grid.cols,grid.rows,grid.side,keys,detail=city)
    (out/'generated/Beijing.mc').write_text(text)
    shutil.copyfile(source/'labels.json',out/'labels.json')
    info.update(tiles=len(keys),detail=city.description())
    info['resource_sha256'] = check(out,info)
    (out/'report.json').write_text(json.dumps(info,indent=2)+'\n')
    print(info['detail'],info['tiles'],flush=True)
