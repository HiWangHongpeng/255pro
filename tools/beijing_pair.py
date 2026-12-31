"""北京四块交界回放的纯计时与地图字段对照。仅使用模拟器文件。"""
import argparse
from base64 import b64encode
import json
from pathlib import Path

from bundle import digest
from tools.activity_fit import distance_m, end_point, inspect, read_activity, timed_records
from tools.ahead_trial import read_schedule, screenshot
from tools.beijing_trial import playback, seam_point, seam_review, SECONDS
from tools.field_memory import measure
from tools.fit_crosscheck import check
from tools.pulse_trial import PLAN

MODES = ('lap','no-lap')
SLOTS = ('control','map')


def sample_id(position):
    """合成直线无重合坐标。由坐标定位输入秒，禁止拿 FIT 时间替代。"""
    if position is None:
        return None
    hits = [s for s in range(SECONDS+5) if distance_m(position,seam_point(s)[::-1])<=1]
    if len(hits)!=1:
        raise ValueError('位置未唯一匹配北京回放输入')
    return hits[0]


def activity(path,mode):
    decoded=check(path)
    stats=inspect(path)
    actions=decoded['actions']
    if (decoded['issues'] or decoded['pauses']!=1 or len(actions['manual'])!=int(mode=='lap')
            or actions['distance'] or decoded['laps']!=1+int(mode=='lap')):
        raise ValueError(f'{path.name} 分圈或暂停不符合计划')
    _,messages,_,windows=read_activity(path)
    laps=[m for m in messages if m.name=='lap']
    session,=[m for m in messages if m.name=='session']
    fixes=[]
    for r in timed_records((m for m in messages if m.name=='record'),windows):
        if r.position_lat is not None and r.position_long is not None:
            index=sample_id((r.position_lat,r.position_long))
            fixes.append([(r.timestamp-windows[0][0])/1000,index])
    if len(fixes)!=stats['timer_gps']:
        raise ValueError('复核定位数不一致')
    return dict(decoded=decoded,fixes=fixes,lap_inputs=[sample_id(end_point(m)) for m in laps],
                summary_input=sample_id(end_point(session)),
                **{key:stats[key] for key in ('crc','timer_s','timer_gps','distance_m','max_gap_s',
                                              'over_5s','finish','lap_check','timer_window_s')})


def compare_round(folder,mode,output):
    folder=Path(folder)
    root=folder/'paired'
    run=root/mode
    source=root/'bj.gpx'
    if source.read_bytes()!=playback('seam'):
        raise ValueError('回放 GPX 与预定轨迹不一致')
    plan=dict(PLAN,stop=1000*SECONDS,save=1000*SECONDS+400)
    if mode=='no-lap':
        del plan['lap']
    elif mode!='lap':
        raise ValueError('未知试验')
    programs=dict(map=digest(folder/'field.prg'),control=digest(root/'control.prg'))
    if programs['map']==programs['control']:
        raise ValueError('字段程序相同')
    times={}
    output.mkdir(parents=True,exist_ok=True)
    data=json.loads((folder/'report.json').read_text())
    result=dict(gpx=digest(source),programs=programs)
    memory=measure(run,SLOTS,SECONDS,output)
    for slot in SLOTS:
        if (run/f'{slot}.sha256').read_text().splitlines()!=[
                programs[slot]+'  /tmp/f.prg',result['gpx']+'  /tmp/a.gpx']:
            raise ValueError('模拟器输入或程序与本地不符')
        start,actions,ms=read_schedule(run/f'{slot}.ui','field',plan=plan,seconds=SECONDS)
        times[slot]=start
        stats=activity(run/f'{slot}.fit',mode)
        stats.update(actions_ms=actions,memory=memory[slot],
                     max_sample_error_ms=max(abs(t-250*i-125) for i,t in enumerate(ms)))
        result[slot]=stats
        if slot=='control':
            screenshot(run,slot,360).save(output/'control.png')
        if slot=='map':
            screen=seam_review(run,data,ms,output,tag=slot,tiles=folder)
            samples=screen.pop('samples')
            (output/'frames.json').write_text(json.dumps(samples)+'\n')
            screen.update(checked=len(samples),unique_x=len({f[2] for f in samples if (f[3] or 0)>=.90}),
                          missing_red=sum(screenshot(run,slot,i).getpixel((130,130))!=(255,0,0)
                                          for i,*_ in samples))
            stats['screen']=screen
    result['play_skew_ms']=abs(times['control']-times['map'])
    if result['play_skew_ms']>500:
        raise ValueError('两组模拟器起播相差超过 500 毫秒')
    a,b=({i for t,i in result[slot]['fixes']} for slot in SLOTS)
    result['input_seconds']=dict(shared=sorted(a&b),only_map=sorted(b-a),only_control=sorted(a-b))
    (output/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def demo(folder,output,target):
    # 仅嵌入已单独核对过散列的项目模拟样本，防止误打包自己的运动记录。
    assets={}
    for mode in MODES:
        saved=json.loads((Path('docs/measurements/beijing/paired')/mode/'report.json').read_text())
        files=[]
        for slot in SLOTS:
            path=folder/'paired'/mode/(slot+'.fit')
            if digest(path)!=saved[slot]['decoded']['sha256']:
                raise ValueError('演示只允许仓库记录的四份模拟 FIT')
            files.append(b64encode(path.read_bytes()).decode())
        image=b64encode((output/mode/'cross-360.png').read_bytes()).decode()
        assets[mode]=dict(fits=files,image=image)
    source=Path(__file__).with_name('fit_mobile.html').read_text()
    target.write_text(source.replace('const examples = null;',f'const examples = {json.dumps(assets)};'),
                      encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--demo',type=Path)
    args=parser.parse_args()
    if args.output.resolve()==Path('docs/measurements/beijing/paired').resolve():
        parser.error('请用独立的输出目录，保留仓库中的模拟样本校验值')
    for mode in MODES:
        r=compare_round(args.folder,mode,args.output/mode)
        print(mode,r['play_skew_ms'],r['input_seconds'])
    if args.demo:
        demo(args.folder,args.output,args.demo)
