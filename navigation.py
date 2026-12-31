"""将原始 GPX 线段按米分区。导航与简化后的显示线独立。"""
import math


def pages(params, route):
    lon, lat, sx, sy = params
    mpp = 111320 / sy
    points = [((x-lon)*sx*mpp, (lat-y)*111320) for x,y in route]
    grid, distances = {}, [0]
    for a,b in zip(points,points[1:]):
        length = math.dist(a,b)
        start = distances[-1]
        distances.append(start+length)
        x,y = map(round,a)
        u,v = map(round,b)
        if (x,y)==(u,v):
            continue
        # 预留 80 米，确保邻格中 50 米以内的线段也参与匹配。
        for i in range((min(x,u)-80)//256,(max(x,u)+80)//256+1):
            for j in range((min(y,v)-80)//256,(max(y,v)+80)//256+1):
                page = grid.setdefault(j*10000+i,[])
                page.extend([x,y,u-x,v-y,round(start),round(start+length)-round(start)])
                if len(page)>6*128 or len(grid)>2000:
                    raise ValueError("导航数据过密或范围过大，请简化或分段")
    return grid,distances


def export_navigation(folder,params,route):
    grid,distances = pages(params,route)
    resources = ['<jsonDataResources>']
    entries = []
    for i,(key,page) in enumerate(sorted(grid.items())):
        resources.append(f'<jsonData id="nav{i}">{page}</jsonData>')
        entries.append(f'{key} => Rez.JsonData.nav{i}')
    resources.append('</jsonDataResources>')
    (folder/'navigation.xml').write_text('\n'.join(resources))
    code = f' const LENGTH={round(distances[-1])};\n'
    code += ' function navigation() { return {\n'+',\n'.join(entries)+'\n}; }\n'
    return code,distances
