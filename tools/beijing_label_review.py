"""从原始高程另画一张记录每条百米线真实高度的图，并核查标注前后的全部像素。"""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import contourpy
import numpy as np
from PIL import Image,ImageDraw

from bundle import digest
from prepare import mosaic
from tools.beijing import Grid, WEST, EAST, NORTH, SOUTH
from tools.beijing_labels import glyph, INDEX
from tools.beijing_resources import check


def contours(cache,grid,expected):
    z,area,files = mosaic((WEST,SOUTH,EAST,NORTH),cache,True)
    if {p.name:digest(p) for p in files}!=expected or not np.isfinite(z).all():
        raise ValueError('高程来源与制图报告不符')
    # 只画高度编码，不从标注或底图颜色推断高度。原图仅有一种百米线颜色。
    levels = Image.new('L',(grid.cols*grid.side,grid.rows*grid.side))
    draw = ImageDraw.Draw(levels)
    x0,y0 = grid.point(area[0],area[3])
    x1,y1 = grid.point(area[2],area[1])
    x = np.linspace(x0,x1,z.shape[1])
    y = np.linspace(y0,y1,z.shape[0])
    for j in range(0,len(y)-1,512):
        for i in range(0,len(x)-1,512):
            sub = z[j:j+513,i:i+513]
            generator = contourpy.contour_generator(x=x[i:i+513],y=y[j:j+513],z=sub)
            for n in range(max(1,int(np.ceil(sub.min()/100))),int(sub.max()//100)+1):
                for line in generator.lines(100*n):
                    draw.line(line.ravel().tolist(),fill=n)
    return levels


def verify_tile(old,new,rows,levels):
    mask = old!=new
    if np.any(old[mask]>1) or np.any(new[mask]!=INDEX):
        raise ValueError('改变了原有线条或写入了非标注颜色')
    expected = np.zeros_like(mask)
    for _,x,y,height,left,top,error in rows:
        if (old[y,x]!=INDEX or int(levels[y,x])*100!=height or not 0<=error<=6):
            raise ValueError('锚点与重绘的百米线高度不一致')
        shape = glyph(height)
        rect = expected[top:top+10,left:left+shape.shape[1]]
        if rect.shape!=shape.shape or rect.any():
            raise ValueError('数字重叠或被切断')
        rect[:] = shape
        dx,dy = left+shape.shape[1]//2-x,top+5-y
        if (abs(dx),abs(dy)) not in [(shape.shape[1]//2+5,0),(0,10)]:
            raise ValueError('标注偏移异常')
        for t in (1,2,3):
            expected[y+np.sign(dy)*t,x+np.sign(dx)*t] = True
    if not np.array_equal(mask,expected):
        raise ValueError('字形或指引线与清单不一致')
    return int(mask.sum())


def review(before,after,cache):
    grid = Grid(4)
    source,data = [json.loads((path/'report.json').read_text()) for path in (before,after)]
    label = data['labels']
    if (label['base']!=check(before,source) or data['resource_sha256']!=check(after,data)
            or label['index']!=digest(after/'labels.json')
            or any(source[k]!=data[k] for k in source if k not in ('pixels','resource_sha256'))
            or (before/'tiles/bitmaps.xml').read_bytes()!=(after/'tiles/bitmaps.xml').read_bytes()):
        raise ValueError('底图或标注文件不一致')
    entries = json.loads((after/'labels.json').read_text())['rows']
    groups = defaultdict(list)
    for row in entries:
        groups[row[0]].append(row)
    if len(entries)!=label['count'] or len(groups)!=label['tiles']:
        raise ValueError('标注总数不符')
    levels = contours(cache,grid,source['dem']['tiles'])
    counts = np.zeros((2,9),dtype=np.int64)
    changed = 0
    for node in ET.parse(after/'tiles/bitmaps.xml').getroot():
        key = int(node.attrib['id'][1:])
        x,y = key%grid.cols*grid.side,key//grid.cols*grid.side
        ref = np.asarray(levels.crop((x,y,x+grid.side,y+grid.side)))
        images = []
        for i,path in enumerate((before,after)):
            with Image.open(path/'tiles'/node.attrib['filename']) as img:
                counts[i] += img.histogram()[:9]
                images.append(np.asarray(img))
        changed += verify_tile(*images,groups.pop(key,[]),ref)
    if groups or any({str(i):int(n) for i,n in enumerate(row) if n}!=report['pixels']
                     for report,row in zip((source,data),counts)):
        raise ValueError('图块或像素总数不符')
    return dict(**label,resource=data['resource_sha256'],total_tiles=data['tiles'],
                pixels=int(counts[0].sum()),roads=int(counts[0,4:8].sum()),water=int(counts[0,2]),
                contours=int(counts[0,[3,8]].sum()),added=changed,heights=dict(sorted(Counter(row[3] for row in entries).items())),
                median_m=float(np.median([r[-1] for r in entries])),
                p95_m=float(np.quantile([r[-1] for r in entries],.95,method='higher')))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before',type=Path)
    parser.add_argument('after',type=Path)
    parser.add_argument('--cache',type=Path,default=Path('build/cache'))
    print(json.dumps(review(**vars(parser.parse_args())),indent=2))
