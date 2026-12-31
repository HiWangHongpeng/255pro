"""给北京四米底图的百米等高线加数字。只在空白或公园底色上绘字，保留原始瓦片。"""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from bundle import digest
from prepare import mosaic
from tools.beijing import Grid, WEST, EAST, NORTH, SOUTH
from tools.beijing_resources import check

# 三列、五行的数字，放大两倍。使用底图原有的百米线颜色。
DIGITS = ((7,5,5,5,7),(2,6,2,2,7),(7,1,7,4,7),(7,1,7,1,7),(5,5,7,1,1),
          (7,4,7,1,7),(7,4,7,5,7),(7,1,2,2,2),(7,5,7,5,7),(7,5,7,1,7))
INDEX = 8
STEP = 128


def glyph(height):
    bits = np.zeros((5,len(str(height))*4-1),dtype=bool)
    for i,c in enumerate(str(height)):
        bits[:,4*i:4*i+3] = (np.array(DIGITS[int(c)])[:,None] & [4,2,1])!=0
    return bits.repeat(2,0).repeat(2,1)


def elevations(z,area,grid,x,y):
    # 按 WGS84 反算位置，独立于原制图时的边界像素取整。越界点不外推。
    left,bottom,right,top = area
    a = (WEST+x/grid.sx-left)*(z.shape[1]-1)/(right-left)
    b = (top-NORTH+y/grid.sy)*(z.shape[0]-1)/(top-bottom)
    i = np.clip(a.astype(int),0,z.shape[1]-2)
    j = np.clip(b.astype(int),0,z.shape[0]-2)
    u,v = a-i,b-j
    value = (1-v)*((1-u)*z[j,i]+u*z[j,i+1])+v*((1-u)*z[j+1,i]+u*z[j+1,i+1])
    return np.where((u>=0)&(u<=1)&(v>=0)&(v<=1),value,np.nan)


def candidates(tile,z,area,grid,ox,oy):
    y,x = np.nonzero(tile==INDEX)
    if not len(x):
        return
    h = elevations(z,area,grid,x+ox,y+oy)
    levels = np.rint(h/100)*100
    err = np.abs(h-levels)
    good = (levels>=100)&(levels<=9900)&(err<=6)
    width = np.where(levels<1000,22,30)
    # 积分图用于一次核对整个字框和两像素安全边距。
    s = np.zeros((tile.shape[0]+1,tile.shape[1]+1),dtype=np.int32)
    np.cumsum(tile>1,axis=0,out=s[1:,1:])
    np.cumsum(s,axis=1,out=s)
    choices = {}
    for direction,(dx,dy) in enumerate(((1,0),(-1,0),(0,1),(0,-1))):
        left = x+dx*(5+width//2)-width//2
        top = y+dy*10-5
        a,b,c,d = left-2,top-2,left+width+2,top+12
        ids = np.flatnonzero(good&(a>=0)&(b>=0)&(c<=tile.shape[1])&(d<=tile.shape[0]))
        count = s[d[ids],c[ids]]-s[b[ids],c[ids]]-s[d[ids],a[ids]]+s[b[ids],a[ids]]
        ids = ids[count==0]
        for t in (1,2,3):
            ids = ids[tile[y[ids]+dy*t,x[ids]+dx*t]<=1]
        if not len(ids):
            continue
        # 每格每方向只保留一个靠近格心的候选点，给相邻图块留出间隔。
        ids = ids[np.argsort((x[ids]%STEP-64)**2+(y[ids]%STEP-64)**2,kind='stable')]
        _,first = np.unique((y[ids]//STEP)*grid.side+x[ids]//STEP,return_index=True)
        for k in ids[first]:
            px,py = int(x[k]),int(y[k])
            rank = (px%STEP-64)**2+(py%STEP-64)**2
            choices.setdefault((py//STEP,px//STEP),[]).append(
                (rank,direction,px,py,int(levels[k]),int(left[k]),int(top[k]),dx,dy,round(float(err[k]),3)))
    for key in sorted(choices):
        yield sorted(choices[key])


def annotate(tile,z,area,grid,key,near):
    ox,oy = key%grid.cols*grid.side,key//grid.cols*grid.side
    output = tile.copy()
    rows = []
    for group in candidates(tile,z,area,grid,ox,oy):
        for _,_,x,y,h,l,t,dx,dy,error in group:
            xx,yy = x+ox,y+oy
            col,row = xx//STEP,yy//STEP
            if any((xx-a)**2+(yy-b)**2<96**2 for j in range(row-1,row+2)
                   for i in range(col-1,col+2) for a,b in near.get((i,j),())):
                continue
            mask = glyph(h)
            box = output[t:t+10,l:l+mask.shape[1]]
            if box.shape!=mask.shape or np.any(box>1):
                raise ValueError('高程数字与已有图形重叠')
            box[mask] = INDEX
            for n in (1,2,3):
                output[y+dy*n,x+dx*n] = INDEX
            near[(col,row)] = [(xx,yy)]
            rows.append([key,x,y,h,l,t,error])
            break
    changed = tile!=output
    if np.any(tile[changed]>1) or np.any(output[changed]!=INDEX):
        raise ValueError('标注改变了已有线条')
    return output,rows


def generate(source,cache,out):
    info = json.loads((source/'report.json').read_text())
    grid = Grid(4)
    if (info['mpp']!=4 or 'detail' in info or info['dem']['interval_m']!=20 or
            'labels' in info or (info['west'],info['north'],info['east'],info['south'])!=(WEST,NORTH,EAST,SOUTH)):
        raise ValueError('请使用未加标注的北京四米、20 米等高距底图')
    if check(source,info)!=info['resource_sha256']:
        raise ValueError('输入底图没有匹配的校验值')
    z,area,files = mosaic((WEST,SOUTH,EAST,NORTH),cache,True)
    if {p.name:digest(p) for p in files}!=info['dem']['tiles'] or not np.isfinite(z).all():
        raise ValueError('高程与底图来源不一致')
    out.mkdir(parents=True)
    dest = out/'tiles'
    dest.mkdir()
    shutil.copytree(source/'generated',out/'generated')
    xml = source/'tiles/bitmaps.xml'
    shutil.copyfile(xml,dest/xml.name)
    rows,near,counts = [],{},Counter()
    keys = sorted(int(item.attrib['id'][1:]) for item in ET.parse(xml).getroot())
    for i,key in enumerate(keys):
        name = f'b{key}.png'
        with Image.open(source/'tiles'/name) as im:
            image,labels = annotate(np.asarray(im),z,area,grid,key,near)
            if labels:
                bitmap = Image.fromarray(image)
                bitmap.putpalette(im.getpalette())
                bitmap.save(dest/name,bits=4)
                rows.extend(labels)
            else:
                shutil.copyfile(source/'tiles'/name,dest/name)
        for color,n in enumerate(np.bincount(image.ravel())):
            counts[color] += int(n)
        if i%250==0:
            print('处理图块',i,'标注',len(rows),flush=True)
    if not rows:
        raise ValueError('未找到可用标注位置')
    index = out/'labels.json'
    index.write_text(json.dumps(dict(columns=['tile','x','y','height_m','left','top','error_m'],rows=rows),
                                separators=(',',':'))+'\n')
    info['labels'] = dict(base=info.pop('resource_sha256'),index=digest(index),count=len(rows),
                          tiles=len({r[0] for r in rows}),max_error_m=max(r[-1] for r in rows))
    info['pixels'] = {str(k):v for k,v in counts.items() if v}
    info['resource_sha256'] = check(out,info)
    (out/'report.json').write_text(json.dumps(info,indent=2)+'\n')
    print(info['labels'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--cache',type=Path,default=Path('build/cache'))
    args = parser.parse_args()
    generate(args.source,args.cache,args.out)
