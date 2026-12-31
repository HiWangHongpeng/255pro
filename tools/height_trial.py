"""原厂记录高程对照。仅用于北京全市加路线模拟器回放，不写入活动。"""
import argparse
import base64
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from bundle import PROJECT,digest
from maps import tracks
from tools.activity_fit import read_activity,timed_records
from tools.ahead_trial import read_schedule,screenshot
from tools.beijing_route_trial import PLAN
from tools.combined_review import activity,compare,hits,verify
from tools.combined_trial import SECONDS,approach
from tools.field_memory import measure
from tools.fit_elevation import height,summary


def vertical(path,route,levels):
    """按定位坐标而非时间寻找输入点，折返时只合并海拔一致的候选。"""
    from garmin_fit_sdk import Decoder,Stream
    _,messages,_,windows=read_activity(path,compact=True)
    raw,errors=Decoder(Stream.from_byte_array(bytearray(path.read_bytes()))).read(
        convert_datetimes_to_dates=False,convert_types_to_strings=False)
    if errors:
        raise ValueError('FIT 高程解码失败')
    for kind,fields in [('record',('altitude','enhanced_altitude')),
                        ('lap',('total_ascent','total_descent')),('session',('total_ascent','total_descent'))]:
        for m,r in zip((v for v in messages if v.name==kind),raw.get(kind+'_mesgs',[]),strict=True):
            for attr in fields:
                a,b=getattr(m,attr),r.get(attr)
                if (a is None)!=(b is None) or (a is not None and abs(a-b)>1e-6):
                    raise ValueError('FIT 两套解码器的高程或爬升不一致')
    records=[m for m in messages if m.name=='record']
    laps=[m for m in messages if m.name=='lap']
    session,=[m for m in messages if m.name=='session']
    stats=summary(records,windows,laps,session)
    rows=[]
    delta=[]
    for m in timed_records(records,windows):
        h=height(m)
        match=[]
        if m.position_lat is not None and m.position_long is not None:
            match=hits((m.position_lat,m.position_long),route)
        refs={levels[i] for i in match}
        ref=next(iter(refs)) if len(refs)==1 else None
        if h is not None and ref is not None:
            delta.append(abs(h-ref))
        rows.append([(m.timestamp-windows[0][0])/1000,match,h,ref])
    stats.update(columns=['elapsed_s','input_s','record_m','dem_m'],rows=rows,compared=len(delta),
                 max_abs_m=round(max(delta),2) if delta else None,
                 p95_abs_m=round(float(np.quantile(delta,.95,method='inverted_cdf')),2) if delta else None)
    return stats


def build(folder,gpx,goal,base,out):
    root=folder/'height'
    src=root/'bj.gpx'
    data=compare(folder,gpx,goal,base,out,elevation=True)
    verify(data)
    run=root/'combined'
    route=next(tracks(src))
    levels=[float(p.text) for p in ET.parse(src).findall('.//{*}trkpt/{*}ele')]
    if len(levels)!=len(route) or not np.isfinite(levels).all():
        raise ValueError('GPX 海拔不完整')
    data['input']=dict(points=len(levels),min_m=min(levels),max_m=max(levels))
    starts=[]
    for slot in ('map','control','single'):
        plan=dict(PLAN,stop=SECONDS*1000,save=SECONDS*1000+400)
        if slot=='single':
            del plan['lap']
        start,actions,_=read_schedule(run/f'{slot}.ui','field',plan=plan,seconds=SECONDS)
        starts.append(start)
        path=run/f'{slot}.fit'
        if slot=='single':
            prg=data['control']['prg']
            if (run/'single.sha256').read_text().splitlines()!=[
                    prg+'  /tmp/f.prg',data['playback']+'  /tmp/a.gpx']:
                raise ValueError('单圈对照的程序或轨迹不同')
            item=data[slot]=activity(path,route)
            item.update(prg=prg,actions_ms=actions,memory=measure(run,[slot],SECONDS,out/'single')[slot],
                        log_empty=not (run/'single.log').read_text().strip())
            screenshot(run,'single',340).save(out/'single.png')
            d=item['decoded']
            if (not item['crc'] or d['issues'] or not d['timing_agrees'] or d['pauses']!=1 or
                    d['laps']!=1 or d['actions']['manual'] or not item['log_empty'] or
                    item['memory']['unknown'] or item['memory']['samples']!=SECONDS*4 or
                    any(not row[1] for row in item['fixes'])):
                raise ValueError('单圈对照记录、计时或内存需核对')
        data[slot]['height']=vertical(path,route,levels)
    data['three_skew_ms']=max(starts)-min(starts)
    if data['three_skew_ms']>500:
        raise ValueError('三组起播时差超限')

    # 允许用同一安装包独立复跑。历史 FIT 只在目录中存在时进行配对。
    prior=folder/'paired'
    if prior.exists():
        raw,_,_=approach(gpx,goal)
        if (prior/'bj.gpx').read_bytes()!=raw:
            raise ValueError('历史轨迹的定位或时间不一致')
        data['prior_playback']=digest(prior/'bj.gpx')
        data['prior']={}
        for slot in ('map','control'):
            if (prior/'combined'/f'{slot}.sha256').read_text().splitlines()!=[
                    data[slot]['prg']+'  /tmp/f.prg',data['prior_playback']+'  /tmp/a.gpx']:
                raise ValueError('历史测试使用了不同的程序或轨迹')
            path=prior/'combined'/f'{slot}.fit'
            item=data['prior'][slot]=activity(path,route)
            item['height']=vertical(path,route,levels)
    (out/'report.json').write_text(json.dumps(data,indent=2)+'\n')
    return data



def steps(raw,offset):
    # 仅用于缩放检查。模拟值每 16 秒变化一次，保留 6 个停止缓冲点。
    if offset not in (0,500):
        raise ValueError('无效的高程对照')
    root=ET.fromstring(raw)
    seg,=root.findall('.//{*}trkseg')
    if len(seg)<102 or root.findall('.//{*}ele'):
        raise ValueError('需要原始的西山模拟回放')
    del seg[102:]
    ns='http://www.topografix.com/GPX/1/1'
    for i,pt in enumerate(seg):
        e=ET.Element('{'+ns+'}ele')
        e.text=str(offset+[200,400,700,900,500,300,300][i//16])
        pt.insert(0,e)
    ET.register_namespace('',ns)
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def model(rows):
    # 经验关系只用于检查模拟记录。原始读数保持不变。
    errors=[abs(h-(ref/5-518)) for _,_,h,ref in rows if h is not None and ref is not None]
    return dict(samples=len(errors),max_abs_m=round(max(errors),3) if errors else None)


def terrain_probe(raw,compensate):
    """仅适用于 SDK 9.3.0 的隔离模拟。禁止用作真实地形、路线或验收输入。"""
    root=ET.fromstring(raw)
    seg,=root.findall('.//{*}trkseg')
    if root.get('creator')!='FR255 Pro simulator' or len(seg)<102:
        raise ValueError('请使用带有 DEM 的模拟器输入')
    del seg[102:]
    if compensate:
        root.set('creator','FR255 Pro synthetic SDK 9.3.0 test only')
        for pt in seg:
            ele=pt.find('{*}ele')
            ele.text=str(round((Decimal(ele.text)+518)*5))
    ET.register_namespace('','http://www.topografix.com/GPX/1/1')
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def calibrate(folder,gpx,goal,control,*,terrain=None):
    raw,_,_=approach(gpx,goal)
    result={}
    starts=[]
    cases=[('base',0),('raised',500)] if terrain is None else [('terrain',False),('probe',True)]
    for key,offset in cases:
        d=folder/key
        src=d/'bj.gpx'
        expected=steps(raw,offset) if terrain is None else terrain_probe(terrain,offset)
        if (src.read_bytes()!=expected or (d/'control.log').read_text().strip()
                or (d/'control.sha256').read_text().splitlines()!=[
                    control+'  /tmp/f.prg',digest(src)+'  /tmp/a.gpx']):
            raise ValueError('对照程序、输入或运行日志异常')
        start,actions,_=read_schedule(d/'control.ui','field',seconds=96,
                                      plan=dict(start=-400,play=0,stop=96000,save=96400))
        starts.append(start)
        path=d/'control.fit'
        line=next(tracks(src))
        reference=expected if terrain is None else terrain_probe(terrain,False)
        levels=[float(e.text) for e in ET.fromstring(reference).findall('.//{*}ele')]
        r=result[key]=activity(path,line)
        if (r['decoded']['issues'] or not r['crc'] or r['decoded']['laps']!=1
                or r['decoded']['pauses'] or not r['decoded']['timing_agrees']):
            raise ValueError('定阶测试记录异常')
        r.update(program=control,playback=digest(src),actions=actions,height=vertical(path,line,levels))
        if terrain is None:
            r['model']=model(r['height']['rows'])
    result['skew_ms']=abs(starts[1]-starts[0])
    if result['skew_ms']>500:
        raise ValueError('高程对照起播时差超限')
    return result


def demo(folder,out):
    """只允许嵌入已经复核的四个模拟文件。"""
    root=PROJECT/'docs/measurements/beijing/height'
    saved=json.loads((root/'report.json').read_text())
    examples={'height':True}
    for key,name,report in [('lap','height',saved),('no-lap','paired',saved['prior'])]:
        fits=[]
        for slot in ('control','map'):
            p=folder/name/'combined'/f'{slot}.fit'
            raw=p.read_bytes()
            if sha256(raw).hexdigest()!=report[slot]['decoded']['sha256']:
                raise ValueError('只允许嵌入已核对的模拟活动')
            fits.append(base64.b64encode(raw).decode())
        shot=root if name=='height' else root.parent/'relief/combined'
        readings=[(t,h,ref) for t,_,h,ref in report['map']['height']['rows'] if h is not None and ref is not None]
        examples[key]=dict(fits=fits,readings=readings,image=base64.b64encode((shot/'340.png').read_bytes()).decode())
    page=(PROJECT/'tools/fit_mobile.html').read_text()
    out.write_text(page.replace('const examples = null;', 'const examples = '+json.dumps(examples)+';'))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('gpx',type=Path)
    p.add_argument('goal',type=int)
    p.add_argument('base',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--probe',type=Path,help='另行复核模拟器高程测试输入')
    p.add_argument('--levels',type=Path,help='另行核对六级固定输入回放')
    p.add_argument('--demo',type=Path)
    args=p.parse_args()
    if args.out.resolve()==(PROJECT/'docs/measurements/beijing/height').resolve():
        p.error('请使用独立目录，保留仓库内已复核的模拟器证据')
    data=build(args.folder,args.gpx,args.goal,args.base,args.out)
    if args.levels:
        result=calibrate(args.levels,args.gpx,args.goal,data['control']['prg'])
        (args.out/'levels.json').write_text(json.dumps(result,indent=2)+'\n')
    if args.probe:
        result=calibrate(args.probe,args.gpx,args.goal,data['control']['prg'],
                         terrain=(args.folder/'height/bj.gpx').read_bytes())
        (args.out/'probe.json').write_text(json.dumps(result,indent=2)+'\n')
    if args.demo:
        demo(args.folder,args.demo)
