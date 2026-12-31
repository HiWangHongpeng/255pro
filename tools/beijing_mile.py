"""全市四米地图与纯计时字段的连续移动、自动圈和手动圈对照。"""
from datetime import datetime,timedelta
import xml.etree.ElementTree as ET

from tools.beijing import Grid,WEST,NORTH

SECONDS=240
HALF=SECONDS//2
GRID=Grid(4)
SLOTS=('auto-map','auto-control','manual-map','manual-control')


def point(second):
    # 每秒向东两像素，四分钟内连续经过四块交界。不代表可通行道路。
    x=28*GRID.side+(second-HALF)*2
    return round(WEST+x/GRID.sx,8),round(NORTH-43*GRID.side/GRID.sy,8)


def playback(coordinates=point):
    root=ET.Element('gpx',version='1.1',creator='FR255 Pro offline simulator',
                    xmlns='http://www.topografix.com/GPX/1/1')
    segment=ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for i in range(SECONDS+5):
        lon,lat=coordinates(i)
        p=ET.SubElement(segment,'trkpt',lat=str(lat),lon=str(lon))
        ET.SubElement(p,'ele').text='50'
        ET.SubElement(p,'time').text=(datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def plan(slot):
    if slot not in SLOTS:
        raise ValueError('未识别的对照组')
    keys=dict(start=-400,play=0)
    if slot.startswith('manual-'):
        keys['lap']=HALF*1000
    return dict(keys,stop=SECONDS*1000,save=SECONDS*1000+400)


def sample_id(position):
    from tools.activity_fit import distance_m
    if position is None:
        return None
    x=(position[1]-WEST)*GRID.sx
    i=round((x-28*GRID.side)/2)+HALF
    if not 0<=i<SECONDS+5 or distance_m(position,point(i)[::-1])>1:
        raise ValueError('FIT 位置不在输入坐标 1 米内')
    return i


def activity(path,locate=sample_id):
    from tools.activity_fit import inspect,read_activity,timed_records,end_point
    from tools.fit_crosscheck import check
    stats=inspect(path)
    decoded=check(path)
    _,messages,_,windows=read_activity(path)
    fixes=[]
    for record in timed_records((m for m in messages if m.name=='record'),windows):
        if record.position_lat is None or record.position_long is None:
            continue
        t=(record.timestamp-windows[0][0])/1000
        fixes.append([t,locate((record.position_lat,record.position_long))])
    if len(fixes)!=stats['timer_gps']:
        raise ValueError('FIT 位置数不符')
    laps=[m for m in messages if m.name=='lap']
    session,=[m for m in messages if m.name=='session']
    return dict(decoded=decoded,fixes=fixes,lap_inputs=[locate(end_point(m)) for m in laps],
                summary_input=locate(end_point(session)),end_trace=stats.get('end_trace'),
                **{key:stats[key] for key in ('crc','timer_s','timer_gps','distance_m','max_gap_s',
                    'over_5s','finish','lap_check','timer_window_s','laps','lap_positions')})


def references(folder,data,coordinates=point):
    # 只解码一次四张瓦片，所有候选画面从相同底图裁切。
    from PIL import Image
    from tools.beijing_trial import simulated_pixel
    side=GRID.side
    bitmap=Image.new('RGB',(2*side,2*side))
    for j in range(2):
        for i in range(2):
            k=(42+j)*GRID.cols+27+i
            with Image.open(folder/'tiles'/f'b{k}.png') as tile:
                bitmap.paste(tile.convert('RGB'),(i*side,j*side))
    if (data['tile_size'],data['mpp'],data['cols'])!=(side,4,GRID.cols):
        raise ValueError('需要全市四米版')
    frames=[]
    for i in range(SECONDS+5):
        x,y=simulated_pixel(GRID,*coordinates(i))
        x-=27*side
        y-=42*side
        if coordinates is point and (x,y)!=(side+(i-HALF)*2,side):
            raise ValueError('模拟十字接缝输入不匹配')
        if not (130<=x<=2*side-130 and 130<=y<=2*side-130):
            raise ValueError('回放超出四块底图范围')
        frames.append(bitmap.crop((x-130,y-130,x+130,y+130)))
    return frames


def compare_gaps(fixes,shown):
    # 只统计两个 FIT 记录端点之间的不同画面位置，不从缺少 record 推断 GPS 失锁。
    indices=set(shown)
    gaps=[]
    for (t,a),(u,b) in zip(fixes,fixes[1:]):
        if u-t>2:
            gaps.append(dict(start_s=t,end_s=u,seconds=u-t,start_input=a,end_input=b,
                             shown_between=sum(a<i<b for i in indices)))
    return gaps


def screen(run,slot,stamps,refs,output):
    import json
    import numpy as np
    from tools.beijing_trial import score
    from tools.ahead_trial import screenshot
    # 横截面避开标题、红点、拖尾和比例尺。全范围搜索，不用预定时刻选择答案。
    def strip(im):
        return np.asarray(im)[76:114:4,35:225:2]
    lookup=np.stack([strip(ref) for ref in refs])
    hits={}
    rows=[]
    for i,t in enumerate(stamps):
        if t<4000:
            continue
        frame=screenshot(run,slot,i)
        observed=strip(frame)
        key=observed.tobytes()
        if key not in hits:
            errors=np.count_nonzero(lookup!=observed,axis=(1,2,3))
            ids=np.flatnonzero(errors==errors.min())
            hits[key]=int(ids[0]) if len(ids)==1 else None
        at=hits[key]
        match=score(frame,refs[at]) if at is not None else None
        red=frame.getpixel((130,130))==(255,0,0)
        rows.append([i,t,at,match,red])
        if i in (80,484,860):
            frame.save(output/f'{slot}-{i}.png')
    (output/f'{slot}-frames.json').write_text(json.dumps(rows,separators=(',',':'))+'\n')
    positions=[i for _,_,i,q,red in rows if red and (q or 0)>=.90]
    return dict(frames=len(rows),matched=len(positions),min_match=min(q or 0 for _,_,_,q,_ in rows),
                missing_red=sum(not row[-1] for row in rows),unique=len(set(positions)),
                backwards=sum(a>b for a,b in zip(positions,positions[1:])),
                first=positions[0] if positions else None,last=positions[-1] if positions else None,
                crossed=HALF in positions,shown=sorted(set(positions)))


def review(folder,output,*,archive=False,trial=None):
    import json
    from bundle import digest
    from tools.ahead_trial import read_schedule,screenshot
    from tools.field_memory import measure
    name='mile' if trial is None else trial.name
    coordinates=point if trial is None else trial.point
    locate=sample_id if trial is None else trial.sample_id
    run=folder/name
    source=run/'bj.gpx'
    if source.read_bytes()!=playback(coordinates):
        raise ValueError('回放文件与预定轨迹不符')
    if archive:
        from pathlib import Path
        stored=Path('docs/measurements/beijing')/name
        expected=json.loads((stored/'report.json').read_text())
        programs=expected['programs']
    else:
        programs=dict(map=digest(folder/'field.prg'),control=digest(run/'control.prg'))
    if programs['map']==programs['control']:
        raise ValueError('对照程序相同')
    refs=references(folder,json.loads((folder/'report.json').read_text()),coordinates)
    output.mkdir(parents=True,exist_ok=True)
    from tools.activity_fit import distance_m
    length=round(sum(distance_m(coordinates(i)[::-1],coordinates(i+1)[::-1]) for i in range(SECONDS)),2)
    result=dict(gpx=digest(source),programs=programs,planned_m=length)
    memory=measure(run,SLOTS,SECONDS,output)
    starts=[]
    for slot in SLOTS:
        kind=slot.split('-')[1]
        if (run/f'{slot}.sha256').read_text().splitlines()!=[
                programs[kind]+'  /tmp/f.prg',result['gpx']+'  /tmp/a.gpx']:
            raise ValueError('容器内的程序或回放文件与本地不一致')
        start,actions,ms=read_schedule(run/f'{slot}.ui','field',plan=plan(slot),seconds=SECONDS)
        starts.append(start)
        stats=activity(run/f'{slot}.fit',locate)
        log=(run/f'{slot}.log').read_text()
        stats.update(actions_ms=actions,memory=memory[slot],
                     log_error=any(msg in log.lower() for msg in ('exception','error','crash')),
                     max_sample_error_ms=max(abs(t-250*i-125) for i,t in enumerate(ms)))
        if kind=='map':
            stats['screen']=screen(run,slot,ms,refs,output)
            stats['gaps_over_2s']=compare_gaps(stats['fixes'],stats['screen']['shown'])
        else:
            screenshot(run,slot,484).save(output/f'{slot}-484.png')
        result[slot]=stats
    result['play_skew_ms']=max(starts)-min(starts)
    for mode in ('auto','manual'):
        a,b=({i for t,i in result[mode+'-'+s]['fixes']} for s in ('map','control'))
        result[mode]=dict(shared=len(a&b),only_map=len(a-b),only_control=len(b-a))
    if trial is not None:
        trial.analyse(run,result)
    (output/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    if archive:
        if result!=expected or any(digest(output/p.name)!=digest(p) for p in stored.glob('*.json')):
            raise ValueError('复算数据与本次存档不符')
    return result


def verify(result):
    if result['play_skew_ms']>500:
        raise ValueError('四组起播时差过大')
    for slot in SLOTS:
        s=result[slot]
        d=s['decoded']
        checks=s['lap_check']
        if (not all(checks[k] for k in ('count_ok','ordered','distance_m_ok','timer_s_ok'))
                or not s['timer_gps'] or abs(s['timer_s']-SECONDS)>2
                or not s['crc'] or not d['timing_agrees'] or d['issues'] or d['pauses'] or s['log_error']
                or len(d['actions']['manual'])!=int(slot.startswith('manual-'))
                or s['memory']['unknown'] or s['memory']['samples']!=4*SECONDS):
            raise ValueError(f'{slot} 记录或采样需要复查')
        if slot.endswith('-map'):
            view=s['screen']
            if (not view['frames'] or view['frames']!=view['matched'] or view['missing_red']
                    or view['backwards'] or not view['crossed']):
                raise ValueError(f'{slot} 画面需要复查')


def demo(folder,target,*,trial=None):
    from base64 import b64encode
    import json
    from pathlib import Path
    from bundle import digest
    name='mile' if trial is None else trial.name
    evidence=Path('docs/measurements/beijing')/name
    saved=json.loads((evidence/'report.json').read_text())
    assets=dict(mile=True)
    for mode,key in [('manual','lap'),('auto','no-lap')]:
        fits=[]
        for kind in ('control','map'):
            slot=mode+'-'+kind
            path=folder/name/f'{slot}.fit'
            if digest(path)!=saved[slot]['decoded']['sha256']:
                raise ValueError('只允许嵌入本次存档的模拟 FIT')
            fits.append(b64encode(path.read_bytes()).decode())
        image=b64encode((evidence/f'{mode}-map-484.png').read_bytes()).decode()
        assets[key]=dict(fits=fits,image=image)
        if trial is not None:
            assets[key]['chart']=trial.chart(saved[mode+'-map'])
    source=Path(__file__).with_name('fit_mobile.html').read_text()
    target.write_text(source.replace('const examples = null;',f'const examples = {json.dumps(assets)};'),
                      encoding='utf-8')


if __name__=='__main__':
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--demo',type=Path)
    parser.add_argument('--archive',action='store_true',help='以仓库记录的程序散列和报告核对原始存档')
    args=parser.parse_args()
    if args.output.resolve()==Path('docs/measurements/beijing/mile').resolve():
        parser.error('请保留仓库中的模拟样本校验值，使用独立的输出目录')
    result=review(args.folder,args.output,archive=args.archive)
    for slot in SLOTS:
        row=result[slot]
        print(slot,row['timer_gps'],row['max_gap_s'],row['lap_inputs'],row['summary_input'],
              row['memory'],{k:v for k,v in row.get('screen',{}).items() if k!='shown'})
    verify(result)
    if args.demo:
        demo(args.folder,args.demo)
