"""北京全市地图模拟定位检查。只用于软件回放，跳跃坐标不构成出行路线。"""
from datetime import datetime,timedelta
from pathlib import Path
import xml.etree.ElementTree as ET

# 每区选择一个 WGS84 抽样点，末尾增补香山和中心城的跨块样本。
SITES = [
    ('东城',116.4106,39.9168),('西城',116.3656,39.9120),
    ('朝阳',116.4612,39.9093),('海淀',116.3077,39.9826),
    ('丰台',116.2805,39.8583),('石景山',116.2169,39.9065),
    ('门头沟',116.0959,39.9380),('房山',116.1396,39.7464),
    ('通州',116.6508,39.9014),('顺义',116.6486,40.1300),
    ('昌平',116.2250,40.2211),('大兴',116.3321,39.7292),
    ('怀柔',116.6264,40.3160),('平谷',117.1150,40.1420),
    ('密云',116.8370,40.3770),('延庆',115.9690,40.4580),
    ('香山',116.19049,39.98979),('中轴',116.39747,39.90872),
]
HOLD = 5
SECONDS = HOLD*len(SITES)+6


def seam_point(i):
    # 以 3 m/s 自西向东穿过城区四张瓦片的公共角点。仅模拟显示，不代表可行走路线。
    from tools.beijing_hd import LEFT, TOP, SIDE, Detail
    grid = Detail()
    x = 17*SIDE+(i-48)*0.75
    return round(LEFT+x/grid.sx,8),round(TOP-17*SIDE/grid.sy,8)


def full_point(i):
    # 两处城区、山地、北京中轴附近的四块交界，最后在平谷检查东部轨迹。
    from tools.beijing import Grid,WEST,NORTH
    g=Grid(4)
    if i<7:
        return 116.3224098,40.0050485
    if i<14:
        return 116.3944411,39.9134208
    if i<21:
        return 116.1423315,40.2524434
    if i<76:
        x,y=28*g.side+(i-48)*.75,43*g.side
    else:
        x,y=g.point(117.1150,40.1420)
        x+=i-84
    return round(WEST+x/g.sx,8),round(NORTH-y/g.sy,8)


def playback(scenario='sites'):
    root = ET.Element('gpx',version='1.1',creator='FR255 Pro Beijing simulator',
                      xmlns='http://www.topografix.com/GPX/1/1')
    seg = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for i in range(SECONDS+5):
        _,lon,lat = SITES[min(i//HOLD,len(SITES)-1)]
        if scenario=='seam':
            lon,lat = seam_point(i)
        elif scenario=="full":
            lon,lat = full_point(i)
        p = ET.SubElement(seg,'trkpt',lat=str(lat),lon=str(lon))
        ET.SubElement(p,'ele').text = '50'
        ET.SubElement(p,'time').text = (datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def simulated_pixel(grid,lon,lat):
    # 本次 FR255 模拟 GPX 先截断为 FIT semicircle，见保存记录。
    # CityField.position 在加 0.5 后先 toFloat 再 floor。制图端仍用原始坐标。
    from tools.beijing import WEST,NORTH
    from math import floor
    from struct import pack,unpack
    def pixel(degrees,origin,scale):
        recorded=int(degrees*2**31/180)*180/2**31
        return floor(unpack('f',pack('f',(recorded-origin)*scale+.5))[0])
    return pixel(lon,getattr(grid,'west',WEST),grid.sx),pixel(lat,getattr(grid,'north',NORTH),-grid.sy)


def expected_view(folder,data,lon,lat,*,missing=(),active=False):
    from PIL import Image
    from tools.beijing import Grid
    from tools.beijing_hd import Detail
    if data['mpp']==4 and 'detail' in data:
        from tools.beijing_center import Center
        detail = Center()
        x,y = simulated_pixel(detail,lon,lat)
        edge = 131 if active else 155
        use_detail = edge<=x<detail.cols*detail.side-edge and edge<=y<detail.rows*detail.side-edge
    else:
        detail = Detail()
        use_detail = 'detail' in data and detail.includes(lon,lat,155)
    grid = detail if use_detail else Grid(data['mpp'])
    size = data['tile_size']
    offset = data['detail']['offset'] if use_detail else 0
    # 按屏幕像素回查原始瓦片，包括落在四块交界处的视野。
    px,py = simulated_pixel(grid,lon,lat) if data['mpp']==4 else grid.point(lon,lat)
    result = Image.new('RGB',(260,260))
    for y in range((py-130)//size,(py+129)//size+1):
        for x in range((px-130)//size,(px+129)//size+1):
            if offset+y*data["cols"]+x in missing:
                continue
            tile = folder/'tiles'/f'b{offset+y*data["cols"]+x}.png'
            if tile.is_file():
                with Image.open(tile) as bitmap:
                    result.paste(bitmap.convert('RGB'),(x*size-px+130,y*size-py+130))
    return result


def score(observed,ref):
    import numpy as np
    # 排除状态文字、时间、暂停内存、轨迹和红点。只统计有图形内容的重合率。
    a,b = [np.asarray(im)[74:156,35:225] for im in (observed,ref)]
    mask = (a.any(axis=2)|b.any(axis=2)) & ~np.all(a==[0,255,255],axis=2)
    mask[45:68,84:107] = False
    return round(float(np.all(a==b,axis=2)[mask].mean()),4) if mask.sum()>=100 else None


def seam_review(folder,data,ms,output,*,tag='bj-map',tiles=None,full=False):
    """从实际屏幕反查相对于瓦片公共角点的横向位移，不能用输入时刻代替画面位置。"""
    from tools.ahead_trial import screenshot
    from tools.beijing_hd import Detail,SIDE
    import numpy as np
    if full:
        from tools.beijing import Grid
        grid=Grid(4)
        if (data.get('mpp'),data.get('tile_size'))!=(4,grid.side):
            raise ValueError('需要全市四米版')
    elif 'detail' not in data:
        raise ValueError('四块交界试验需要增强版')
    images = {}
    for second in (range(21,76) if full else range(SECONDS+5)):
        lon,lat = full_point(second) if full else seam_point(second)
        delta = simulated_pixel(grid,lon,lat)[0]-28*grid.side if full else Detail().point(lon,lat)[0]-17*SIDE
        images[delta] = expected_view(tiles or folder.parent,data,lon,lat)
    frames = []
    # 先用一条横截面选取候选位移，再核对整个抽样区域。
    strip = np.stack([np.asarray(im)[80:101:3,35:225] for im in images.values()])
    for i,t in enumerate(ms):
        if t<4000 or (full and not 25000<=t<75000):
            continue
        shot = screenshot(folder,tag,i)
        px = np.asarray(shot)
        errors = np.count_nonzero(strip!=px[80:101:3,35:225],axis=(1,2,3))
        dx = list(images)[int(errors.argmin())]
        ratio = score(shot,images[dx])
        trace = int(np.all(px[127:134,35:125]==[0,255,255],axis=2).sum())
        frames.append([i,t,dx,ratio,trace])
        if i in ((132,196,268) if full else (40,196,360)):
            shot.save(output/f'cross-{i}.png')
    confirmed = [x for x in frames if x[3] is not None and x[3]>=.90]
    if not confirmed:
        raise ValueError('没有匹配底图的画面')
    return dict(columns=['frame','ms','x_px','match','cyan_pixels'],samples=frames,
                confirmed=len(confirmed),min_x=min(x[2] for x in confirmed),
                max_x=max(x[2] for x in confirmed),
                backwards=sum(a[2]>b[2] for a,b in zip(confirmed,confirmed[1:])),
                crosses=any(x[2]==0 for x in confirmed),end_trace=frames[-1][-1])


def review(folder,output,scenario='sites'):
    import json
    from bundle import digest
    from tools.ahead_trial import screenshot,read_schedule
    from tools.activity_fit import inspect
    from tools.fit_crosscheck import check
    from tools.field_memory import measure
    from tools.pulse_trial import PLAN
    tag = 'bj-map'
    output.mkdir(parents=True,exist_ok=True)
    data = json.loads((folder.parent/'report.json').read_text())
    if (folder/'bj.gpx').read_bytes()!=playback(scenario):
        raise ValueError('模拟器轨迹不同')
    prg = digest(folder.parent/'field.prg')
    if (folder/'bj-map.sha256').read_text().splitlines()!=[
            prg+'  /tmp/f.prg',digest(folder/'bj.gpx')+'  /tmp/a.gpx']:
        raise ValueError('设备侧文件校验失败')
    plan = dict(PLAN,stop=1000*SECONDS,save=1000*SECONDS+400)
    _,actions,ms = read_schedule(folder/'bj-map.ui','field',plan=plan,seconds=SECONDS)
    points = []
    cases=[(name,lon,lat,(i*HOLD+4)*4) for i,(name,lon,lat) in enumerate(SITES)] if scenario=='sites' else []
    if scenario=='full':
        cases=[(name,*full_point(t),t*4) for name,t in (('城区北部',5),('中轴附近',12),('山地',19))]
    for i,(name,lon,lat,frame) in enumerate(cases):
        ref = expected_view(folder.parent,data,lon,lat)
        shot = screenshot(folder,tag,frame)
        match = score(shot,ref)
        shot.save(output/f'bj-{i:02}.png')
        points.append(dict(name=name,frame=frame,ms=ms[frame],match=match,
                           red=shot.getpixel((130,130))==(255,0,0)))
    no_red = [i for i,t in enumerate(ms) if t>=4000 and
              screenshot(folder,tag,i).getpixel((130,130))!=(255,0,0)]
    fit = inspect(folder/'bj-map.fit')
    decoded = check(folder/'bj-map.fit')
    memory = measure(folder,[tag],SECONDS,output)[tag]
    r = dict(prg=prg,iq=digest(folder.parent/'FR255-Pro-BJ-Beta.iq'),sites=points,
             missing_red=no_red,actions=actions,frames=len(ms),memory=memory,
             max_deviation_ms=max(abs(t-125-250*i) for i,t in enumerate(ms)),
             fit={k:fit[k] for k in ('crc','timer_gps','max_gap_s','over_5s','finish')},
             decoded=decoded)
    if scenario in ('seam','full'):
        r['seam'] = seam_review(folder,data,ms,output,full=scenario=='full')
    if scenario=='full':
        import numpy as np
        east=screenshot(folder,tag,368)
        east.save(output/'pinggu.png')
        r['east_trace']=int(np.all(np.asarray(east)[127:134,95:122]==[0,255,255],axis=2).sum())
        r['east_match']=max(score(east,expected_view(folder.parent,data,*full_point(t))) or 0
                            for t in range(88,95))
    (output/'trial.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    return r


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target',type=Path)
    parser.add_argument('--review',type=Path)
    parser.add_argument('--scenario',choices=('sites','seam','full'),default='sites')
    args = parser.parse_args()
    if args.review:
        result = review(args.target,args.review,args.scenario)
        print([(p['name'],p['match'],p['red']) for p in result['sites']])
        print('缺少红点',len(result['missing_red']),'内存',result['memory'])
        if args.scenario=='full' and (result['east_trace']<5 or result['east_match']<.90):
            parser.exit(1,'需要复核平谷轨迹')
        if args.scenario in ('seam','full'):
            s = result['seam']
            print({k:v for k,v in s.items() if k!='samples'})
            if not (s['min_x']<0<s['max_x'] and not s['backwards'] and s['end_trace']
                    and s['confirmed']==len(s['samples']) and not result['missing_red']):
                parser.exit(1,'未确认连续跨块显示\n')
        if any(not p['red'] or p['match'] is None or p['match']<.90 for p in result['sites']):
            parser.exit(1,'有未确认画面\n')
        if result['missing_red'] or result['memory']['unknown']:
            parser.exit(1,'需要复核定位点或内存读数\n')
        if not result['fit']['crc'] or not result['decoded']['timing_agrees']:
            parser.exit(1,'原厂活动文件复核失败\n')
    else:
        args.target.write_bytes(playback(args.scenario))
