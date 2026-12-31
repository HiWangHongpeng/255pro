"""按米分区导航线段，保留原始 GPX 里程和独立的显示线。"""
import math
from resource_index import lookup


class DensePage(ValueError):
    pass


def compact(points, distances):
    """在原始里程比例处核对米制整数端点连线。偏差超过 1 米就拆分。"""
    rounded = [(round(x),round(y)) for x,y in points]
    keep = [0]
    stack = [(0,len(points)-1)]
    while stack:
        i,j = stack.pop()
        span = distances[j]-distances[i]
        split = None
        if j>i+1 and span>0:
            # 限制新合并段的长度和每次扫描的工作量。原有稀疏长段原样保留。
            if span>200 or j-i>512:
                split = (i+j)//2
            else:
                x,y = rounded[i]
                u,v = rounded[j]
                worst = 1.0
                for k in range(i+1,j):
                    t = (distances[k]-distances[i])/span
                    a,b = points[k]
                    error = math.hypot(a-x-t*(u-x),b-y-t*(v-y))
                    if error>worst:
                        worst,split = error,k
        if split is None:
            keep.append(j)
        else:
            stack.extend([(split,j),(i,split)])
    return keep


def index_pages(points, distances, indices):
    grid = {}
    for a,b in zip(indices,indices[1:]):
        x,y = map(round,points[a])
        u,v = map(round,points[b])
        if (x,y)==(u,v):
            continue
        # 预留 80 米，确保邻格中 50 米以内的线段也参与匹配。
        for i in range((min(x,u)-80)//256,(max(x,u)+80)//256+1):
            for j in range((min(y,v)-80)//256,(max(y,v)+80)//256+1):
                page = grid.setdefault(j*10000+i,[])
                page.extend([x,y,u-x,v-y,round(distances[a]),round(distances[b])-round(distances[a])])
                if len(page)>6*128:
                    raise DensePage("导航数据过密，单页超过 128 段，请简化或分段")
                if len(grid)>2000:
                    raise ValueError("导航范围过大，请分段")
    return grid


def plan(params, route):
    lon, lat, sx, sy = params
    mpp = 111320 / sy
    points = [((x-lon)*sx*mpp, (lat-y)*111320) for x,y in route]
    distances = [0]
    for a,b in zip(points,points[1:]):
        distances.append(distances[-1]+math.dist(a,b))
    indices = range(len(points))
    try:
        grid = index_pages(points,distances,indices)
    except DensePage:
        indices = compact(points,distances)
        grid = index_pages(points,distances,indices)
    return grid,distances,indices


def pages(params,route):
    grid,distances,_ = plan(params,route)
    return grid,distances


def export_navigation(folder,params,route):
    grid,distances,indices = plan(params,route)
    resources = ['<jsonDataResources>']
    entries = []
    for i,(key,page) in enumerate(sorted(grid.items())):
        resources.append(f'<jsonData id="nav{i}">{page}</jsonData>')
        entries.append((key,f'Rez.JsonData.nav{i}'))
    resources.append('</jsonDataResources>')
    (folder/'navigation.xml').write_text('\n'.join(resources))
    code = f' const LENGTH={round(distances[-1])};\n'
    # 与导航页同一米制坐标系。终点独立于当前分块和活动摘要。
    lon,lat,sx,sy = params
    x,y = route[-1]
    code += f' const END_X={round((x-lon)*sx*(111320/sy))}; const END_Y={round((lat-y)*111320)};\n'
    code += lookup('navigation',entries)
    return code,distances,indices
