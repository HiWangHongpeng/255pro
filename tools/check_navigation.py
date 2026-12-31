"""从编译输入读回导航页，逐点复核位置和原始里程。"""
import json
import math
import re
import xml.etree.ElementTree as ET


def read_pages(build):
    text = (build/'generated/Offline.mc').read_text()
    rows = re.findall(r'key==(-?\d+)\) \{ return Rez.JsonData\.(nav\d+);',text)
    keys = {name:int(key) for key,name in rows}
    if not 0<len(rows)<=2000 or len(set(keys.values()))!=len(rows):
        raise ValueError('导航页索引缺失、超限或重复')
    pages = {}
    for node in ET.parse(build/'tiles/navigation.xml').getroot():
        name = node.get('id')
        if node.tag!='jsonData' or name not in keys or keys[name] in pages:
            raise ValueError('导航页资源与索引不符')
        values = json.loads(node.text or 'null')
        if (not isinstance(values,list) or not 0<len(values)<=128*6 or len(values)%6
                or not all(type(n) is int for n in values)):
            raise ValueError('导航页格式或线段数量无效')
        segments = [values[i:i+6] for i in range(0,len(values),6)]
        if any((dx==dy==0) or start<0 or length<0 for _,_,dx,dy,start,length in segments):
            raise ValueError('导航页含退化线段或无效里程')
        # 手表端按起始里程二分定位前方线段。允许页面跳过远处线段。
        if any(a[4]+a[5]>b[4] for a,b in zip(segments,segments[1:])):
            raise ValueError('导航页线段里程重叠或倒序')
        pages[keys[name]] = segments
    if len(pages)!=len(rows):
        raise ValueError('导航页资源缺失')
    return pages


def deviation(page,x,y,at):
    # 里程端点四舍五入，允许 ±0.5 米。在满足里程约束的子段上计算最近距离。
    best = math.inf
    for u,v,dx,dy,start,length in page:
        delta = at-start
        if delta < -.500001 or delta>length+.500001:
            continue
        lo,hi = 0,1
        if length:
            lo = max(0,(delta-.500001)/length)
            hi = min(1,(delta+.500001)/length)
        t = min(hi,max(lo,((x-u)*dx+(y-v)*dy)/(dx*dx+dy*dy)))
        best = min(best,math.hypot(x-u-t*dx,y-v-t*dy))
    return best


def verify_navigation(build,params,route,retained):
    pages = read_pages(build)
    lon,lat,sx,sy = params
    worst = distance = 0
    previous = None
    for n,(a,b) in enumerate(route,1):
        x,y = (a-lon)*sx*(111320/sy),(lat-b)*111320
        if previous is not None:
            distance += math.dist(previous,(x,y))
        previous = (x,y)
        page = pages.get(math.floor(y/256)*10000+math.floor(x/256),[])
        error = deviation(page,x,y,distance)
        if error>1.000001:
            raise ValueError(f'第 {n} 个 GPX 点没有位置和里程均匹配的导航线段')
        worst = max(worst,error)
    constants = re.findall(r'const END_X=(-?\d+); const END_Y=(-?\d+);',
                           (build/'generated/Offline.mc').read_text())
    if constants != [(str(round(x)),str(round(y)))]:
        raise ValueError('导航终点与 GPX 末点不一致')
    return dict(pages=len(pages),max_page_segments=max(map(len,pages.values())),
                retained_points=retained,checked_points=len(route),max_error_m=round(worst,4))
