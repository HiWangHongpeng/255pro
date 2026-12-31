"""北京四米网格矢量图的制图、分块与可逆编码。原型独立于现有位图包。"""
from collections import Counter
import json
from math import ceil
from pathlib import Path

from bundle import digest
from tools.beijing import COLORS, WEST, NORTH, SOUTH, EAST, Grid, read_features, relief

# 每块含 255 个间隔，两侧端点都可以用一个字节表示。
SIDE=255
SCALE=4
GRID=Grid(SCALE)
COLS=ceil((EAST-WEST)*GRID.sx/SIDE)
ROWS=ceil((NORTH-SOUTH)*GRID.sy/SIDE)


def split(a,b):
    """线段与网格边界相交时，两侧用同一个取整交点，块内坐标位于 0..255。"""
    if a==b:
        return
    dx,dy=b[0]-a[0],b[1]-a[1]
    cuts=set()
    for p,q in zip(a,b):
        for edge in range((min(p,q)//SIDE+1)*SIDE,max(p,q),SIDE):
            cuts.add((edge-p)/(q-p))
    start=a
    for t in sorted(cuts)+[1]:
        end=b if t==1 else (round(a[0]+dx*t),round(a[1]+dy*t))
        if start!=end:
            x=min(start[0],end[0])//SIDE
            y=min(start[1],end[1])//SIDE
            if 0<=x<COLS and 0<=y<ROWS:
                yield y*COLS+x,(start[0]-x*SIDE,start[1]-y*SIDE),(end[0]-x*SIDE,end[1]-y*SIDE)
        start=end


def parts(points):
    last=None
    run=[]
    for a,b in zip(points,points[1:]):
        if a==b:
            continue
        if a[0]//SIDE==b[0]//SIDE and a[1]//SIDE==b[1]//SIDE:
            x,y=a[0]//SIDE,a[1]//SIDE
            if not (0<=x<COLS and 0<=y<ROWS):
                continue
            pieces=((y*COLS+x,(a[0]%SIDE,a[1]%SIDE),(b[0]%SIDE,b[1]%SIDE)),)
        else:
            pieces=split(a,b)
        for key,p,q in pieces:
            if last!=key or len(run)==255 or run[-1]!=p:
                if run:
                    yield last,run
                last=key
                run=[p]
            run.append(q)
    if run:
        yield last,run


def decode(raw):
    offset=0
    while offset<len(raw):
        if offset+2>len(raw):
            raise ValueError('不完整的矢量头')
        kind,count=raw[offset:offset+2]
        offset+=2
        if not 1<=kind<=7 or count<2 or offset+count*2>len(raw):
            raise ValueError('无效的图层或顶点数')
        yield kind,list(zip(raw[offset:offset+count*2:2],raw[offset+1:offset+count*2:2]))
        offset+=count*2


def covered(path):
    from shapely import Polygon,box,prepare
    points=[GRID.point(*map(float,line.split())) for line in path.read_text().splitlines() if len(line.split())==2]
    region=Polygon(points)
    if not region.is_valid:
        raise ValueError('北京提取边界无效')
    prepare(region)
    return {y*COLS+x for y in range(ROWS) for x in range(COLS)
            if region.intersects(box(x*SIDE,y*SIDE,(x+1)*SIDE,(y+1)*SIDE))}


class Encoder:
    def __init__(self,keys):
        self.tiles={k:bytearray() for k in keys}
        self.lines=Counter()
        self.segments=Counter()

    def add(self,kind,points):
        for key,run in parts(points):
            if key not in self.tiles:
                continue
            raw=self.tiles[key]
            raw.extend((kind,len(run)))
            for p in run:
                raw.extend(p)
            self.lines[kind]+=1
            self.segments[kind]+=len(run)-1

    def line(self,coords,kind):
        # 等高线只简化到不足一像素，分块在简化之后执行。道路保留量化后的原始节点。
        from shapely import LineString
        pairs=zip(coords[::2],coords[1::2])
        reduced=LineString(list(pairs)).simplify(0.65,preserve_topology=False)
        self.add(kind,[(round(x),round(y)) for x,y in reduced.coords])


def generate(base,cache,out):
    pbf,polygon=base/'beijing.osm.pbf',base/'beijing.poly'
    keys=covered(polygon)
    enc=Encoder(keys)
    print('分块',len(keys),flush=True)
    ways=read_features(pbf,GRID)
    for k in range(1,8):
        if k==3:
            dem=relief(GRID,enc,cache,40)
        else:
            for line in ways[k]:
                enc.add(k,line)
        print('图层',k,enc.lines[k],enc.segments[k],flush=True)
    folder=out/'raw'
    folder.mkdir(parents=True)
    sizes={}
    for key in sorted(keys):
        raw=enc.tiles[key]
        sizes[key]=len(raw)
        (folder/f'{key}.bin').write_bytes(raw)
    info=dict(sha256=fingerprint(out),cols=COLS,rows=ROWS,mpp=SCALE,side=SIDE,tiles=len(keys),
              bytes=sum(sizes.values()),largest=max(sizes.values()),pbf=digest(pbf),
              polygon=digest(polygon),dem=dem,palette=COLORS,lines=dict(enc.lines),
              segments=dict(enc.segments))
    (out/'vector.json').write_text(json.dumps(info,indent=2)+'\n')
    print(info['bytes'],info['largest'],flush=True)


def render_bytes(raw):
    """附加外接矩形，手表只对与视野相交的折线读取顶点。"""
    data=bytearray()
    for kind,points in decode(raw):
        x,y=zip(*points)
        data.extend((kind,len(points),min(x),min(y),max(x),max(y)))
        for point in points:
            data.extend(point)
    return bytes(data)


def index(records):
    text=f'''module Beijing {{
 const WEST={WEST}d;
 const NORTH={NORTH}d;
 const SX={GRID.sx}d;
 const SY={GRID.sy}d;
 const COLS={COLS};
 const ROWS={ROWS};
 const SIZE={SIDE};
 const MPP={SCALE};
 const OFFSET=0;
 const LEFT=0.0d;
 const TOP=0.0d;
 const DETAIL_X=0.0d;
 const DETAIL_Y=0.0d;
 const WIDTH=0;
 const HEIGHT=0;
'''
    # 按页首编号二分，避免常驻每个图块的独立符号。
    def tree(keys,indent):
        if len(keys)==1:
            k=keys[0]
            return f'{indent}return [Rez.JsonData.v{k},key-{k}];\n'
        mid=len(keys)//2
        return (f'{indent}if (key<{keys[mid]}) {{\n'+tree(keys[:mid],indent+' ')+
                f'{indent}}} else {{\n'+tree(keys[mid:],indent+' ')+indent+'}\n')
    keys=sorted(records)
    calls=[' function tile(key) {',f'  if (key<{keys[0]}) {{ return null; }}']
    methods=[]
    for i in range(0,len(keys),32):
        cond=f'if (key<{keys[i+32]}) ' if i+32<len(keys) else ''
        calls.append(f'  {cond}{{ return part{i}(key); }}')
        methods.append(f' function part{i}(key) {{\n'+tree(keys[i:i+32],'  ')+' }')
    return text+'\n'.join(calls+[' }']+methods)+'\n}\n'


def fingerprint(folder):
    from hashlib import sha256
    h=sha256()
    for p in sorted((folder/'raw').glob('*.bin')):
        h.update(int(p.stem).to_bytes(4,'big'))
        h.update(sha256(p.read_bytes()).digest())
    return h.hexdigest()


def resources(folder):
    from base64 import b64encode
    info=json.loads((folder/'vector.json').read_text())
    if (info['cols'],info['rows'],info['side'],info['mpp'])!=(COLS,ROWS,SIDE,SCALE) or info['sha256']!=fingerprint(folder):
        raise ValueError('地图参数或资源校验值已变更')
    pages={}
    total=0
    for f in (folder/'raw').glob('*.bin'):
        key=int(f.stem)
        if key<0 or key>=COLS*ROWS or f.stem!=str(key):
            raise ValueError('地图块编号无效')
        raw=render_bytes(f.read_bytes())
        total+=len(raw)
        pages[key]=b64encode(raw).decode('ascii') if raw else '-'
    dest=folder/'tiles'
    src=folder/'generated'
    dest.mkdir(exist_ok=True)
    src.mkdir(exist_ok=True)
    records=paginate(pages)
    (src/'Beijing.mc').write_text(index(records))
    longest=max(sum(map(len,group)) for group in records.values())
    with (dest/'lines.xml').open('w') as file:
        print('<jsonDataResources>',file=file)
        for name in sorted(records):
            print(f'<jsonData id="v{name}">{json.dumps(records[name])}</jsonData>',file=file)
        print('</jsonDataResources>',file=file)
    info.update(pages=len(records),max_page_chars=longest,render_bytes=total)
    (folder/'report.json').write_text(json.dumps(info,indent=2)+'\n')
    print('资源',len(records),longest,total,flush=True)


# 过多资源名称会使 FR255 在初始化 Rez 时耗尽内存。按连续编号合页，
# 只解码屏幕覆盖的图块，限制一次载入的字符串长度和元素个数。
LIMIT=20000


def paginate(tiles):
    records={}
    size=0
    prev=None
    group=[]
    for k in sorted(tiles):
        text=tiles[k]
        if not text or len(text)>LIMIT:
            raise ValueError(f'图块 {k} 无法装入单页')
        if prev is None or prev+1!=k or size+len(text)>LIMIT or len(group)>=48:
            group=[]
            records[k]=group
            size=0
        group.append(text)
        size+=len(text)
        prev=k
    if not records or len(records)>1900:
        raise ValueError('资源页数量超出矢量试验预算')
    return records


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--reuse',action='store_true')
    args=p.parse_args()
    if not args.reuse:
        generate(Path('build/beijing'),Path('build/cache'),args.output)
    resources(args.output)
