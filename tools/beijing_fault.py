"""北京双层位图故障对照，故障索引只能写入独立模拟器项目。"""

from hashlib import sha256

# 对应北京 18 点输入中西城的增强图邻块、朝阳的全市图邻块、海淀的中心块和石景山的中心块。
MISSING=(10711,1209,1083)
BROKEN=1163


# SDK 9.3.1 中逐一核对的黄色文字区域。改动字体或换肤时需要重新复核。
LABELS={
    'BASE MAP':'1e36da320d3e1d5b64d017be3354a7a14e4838e82f9e6a0efb31d2a16443c253',
    'MAP EDGE':'0fddee27c49f52b2f2e2bbdd72bdd5550b3b21d72cd26acc57753c511c83f3cb',
    'NO MAP':'48cd2d3ffa1557db8989961255b5d651f4725f57894c7e273164dc90cb59bdbd',
    'MAP OFF':'b7b00e5fabc8602a02a0289ebcd51e7b43c9f62bfe752833f81d53ccbbd12c01',
}


def read_label(frame,top):
    box=(95,55,165,69) if top else (95,105,165,120)
    digest=sha256(frame.crop(box).convert('RGB').tobytes()).hexdigest()
    return next((name for name,value in LABELS.items() if digest==value),None)


def inject(source):
    start=' function tile(key) {'
    if (source.count(start)!=1 or 'const OFFSET=10000;' not in source or
            'const COLS=41;' not in source or 'const SIZE=384;' not in source or
            'SIM_FAULT' in source):
        raise ValueError('仅支持固定的北京增强版索引')
    code=[]
    for key in (*MISSING,BROKEN):
        if source.count(f'return Rez.Drawables.b{key};')!=1:
            raise ValueError(f'找不到拟测试的图块 {key}')
        action='throw new Toybox.Lang.Exception();' if key==BROKEN else 'return null;'
        code.append(f'  if (key=={key}) {{ Toybox.System.println("SIM_FAULT {key}"); {action} }}')
    return source.replace(start,'\n'.join([start,*code]))


def review(folder,output):
    import json
    from bundle import digest
    from tools.beijing_resources import check as assets
    from tools.beijing_trial import SITES,HOLD,SECONDS,expected_view,score,playback
    from tools.ahead_trial import read_schedule,screenshot
    from tools.pulse_trial import PLAN
    from tools.field_memory import measure
    from tools.activity_fit import inspect
    from tools.fit_crosscheck import check

    root=folder/'protection'
    run=root/'sites'
    gpx=root/'bj.gpx'
    data=json.loads((folder/'report.json').read_text())
    if 'detail' not in data or gpx.read_bytes()!=playback():
        raise ValueError('需要增强版和固定的 18 点 GPX')
    programs=dict(map=digest(folder/'field.prg'),fault=digest(root/'fault.prg'))
    if programs['map']==programs['fault']:
        raise ValueError('程序应不同')
    result=dict(gpx=digest(gpx),programs=programs,resources=assets(folder),
                iq=digest(folder/'FR255-Pro-BJ-Beta.iq'))
    output.mkdir(exist_ok=True,parents=True)
    memory=measure(run,list(programs),SECONDS,output)
    plan=dict(PLAN,stop=1000*SECONDS,save=1000*SECONDS+400)
    starts={}
    stamps={}
    for name,key in programs.items():
        if (run/(name+'.sha256')).read_text().splitlines()!=[
                key+'  /tmp/f.prg',result['gpx']+'  /tmp/a.gpx']:
            raise ValueError('程序或 GPX 不匹配')
        starts[name],actions,ms=read_schedule(run/(name+'.ui'),'field',plan=plan,seconds=SECONDS)
        stamps[name]=ms
        file=run/(name+'.fit')
        fit=inspect(file)
        decoded=check(file)
        logs=(run/(name+'.log')).read_text()
        failures=[line.strip() for line in logs.splitlines() if 'SIM_FAULT' in line]
        if failures and name=='map':
            raise ValueError('正常程序出现故障注入标记')
        result[name]=dict(decoded=decoded,memory=memory[name],actions_ms=actions,
                          max_sample_error_ms=max(abs(t-i*250-125) for i,t in enumerate(ms)),
                          log=failures,fit={k:fit[k] for k in ('crc','timer_s','timer_gps','max_gap_s',
                                          'over_5s','finish','lap_check','timer_window_s')})
    result['skew_ms']=abs(starts['map']-starts['fault'])
    sites=[]
    for i,(name,lon,lat) in enumerate(SITES):
        n=(i*HOLD+4)*4
        row=dict(name=name,frame=n)
        for slot in programs:
            frame=screenshot(run,slot,n)
            if slot=='fault' and i in (1,2,4):
                ref=expected_view(folder,{k:v for k,v in data.items() if k!='detail'},lon,lat,
                                  missing=MISSING)
            elif slot=='map' or not i:
                ref=expected_view(folder,data,lon,lat)
            else:
                ref=None
            row[slot]=dict(ms=stamps[slot][n],red=frame.getpixel((130,130))==(255,0,0),
                           match=score(frame,ref) if ref is not None else None)
            frame.save(output/f'{slot}-{i:02}.png')
        if i:
            row['fault']['label']=read_label(frame,i in (1,2,4))
        sites.append(row)
    result['sites']=sites
    # 只比较手工复核的后段 MAP OFF 区域。计时内容不参与标题比较。
    def label(im):
        return im.crop((57,99,203,125)).tobytes()
    def clock(im):
        return im.crop((65,128,195,157)).tobytes()
    off=label(screenshot(run,'fault',90*4))
    paused=set()
    moving=set()
    retry=[]
    start=None
    for n,ms in enumerate(stamps['fault']):
        frame=screenshot(run,'fault',n)
        if ms>=24000 and label(frame)==off and start is None:
            start=ms
        if start is not None and (label(frame)!=off or frame.getpixel((130,130))==(255,0,0)):
            retry.append(n)
        if 30000<=ms<34000:
            paused.add(clock(frame))
        if 40000<=ms<90000:
            moving.add(clock(frame))
    result['fallback']=dict(off_ms=start,changed_title_or_red=retry,
                            paused_clocks=len(paused),resumed_clocks=len(moving))
    (output/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    return result


def verify(r):
    from tools.beijing_trial import SITES,SECONDS
    if [row['name'] for row in r['sites']]!=[s[0] for s in SITES]:
        raise ValueError('需要完整的 18 个位置')
    if r['map']['log'] or r['fault']['log']!=[f'SIM_FAULT {k}' for k in (*MISSING,BROKEN)]:
        raise ValueError('故障注入顺序或次数不符')
    if r['skew_ms']>500:
        raise ValueError('两次起播相差超过 500 毫秒')
    for slot in ('map','fault'):
        d=r[slot]
        decoded=d['decoded']
        if (not d['fit']['crc'] or not decoded['timing_agrees'] or decoded['issues']
                or decoded['pauses']!=1 or len(decoded['actions']['manual'])!=1):
            raise ValueError(f'{slot} FIT 计时或分圈异常')
        if d['memory']['unknown'] or d['memory']['samples']!=4*SECONDS:
            raise ValueError(f'{slot} 需要人工复核内存图案')
    expected={1:'BASE MAP',2:'MAP EDGE',3:'NO MAP',4:'BASE MAP'}
    for i,row in enumerate(r['sites']):
        if i and row['fault'].get('label')!=expected.get(i,'MAP OFF'):
            raise ValueError(f'第 {i+1} 个位置的提示文字需要复核')
        for slot in ('map','fault'):
            visible=slot=='map' or i in (0,1,2,4)
            evidence=row[slot]
            if visible!=evidence['red'] or visible and (evidence['match'] or 0)<.90:
                raise ValueError(f'{slot} 第 {i+1} 个位置需要复核')
    f=r['fallback']
    if (not 25000<=(f['off_ms'] or -1)<30000 or f['changed_title_or_red']
            or f['paused_clocks']!=1 or f['resumed_clocks']<2):
        raise ValueError('故障后的显示或计时异常')


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    result=review(args.folder,args.output)
    print(result['fallback'])
    verify(result)
