"""同一条北京步道，分别比较零次、早按、晚按和两次手动分圈。"""
import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from bundle import digest
from maps import tracks
from tools.activity_fit import inspect, read_activity
from tools.ahead_trial import read_schedule, screenshot
from tools.combined_review import activity
from tools.field_memory import measure

SECONDS = 78
TIMES = {'none': (), 'near': (13,), 'far': (46,), 'both': (13,46)}
FIELDS = ('control','map')
ROOT = Path(__file__).resolve().parents[1]/'docs/measurements/beijing'


def plan(mode):
    commands = dict(start=-400,play=0)
    for key,t in zip(('lap','lap2'),TIMES[mode]):
        commands[key] = t*1000
    return dict(commands,stop=SECONDS*1000,save=SECONDS*1000+400)


def bounds(session,laps):
    """北京不跨日界线。任一坐标缺失时保留未知。"""
    def box(m):
        return [m.nec_lat,m.nec_long,m.swc_lat,m.swc_long]
    boxes = [box(m) for m in laps]
    total = box(session)
    if not boxes or any(None in row for row in [total,*boxes]):
        return dict(first=None,union=None)
    union = [fn(values) for fn,values in zip((max,max,min,min),zip(*boxes),strict=True)]
    return dict(first=total==boxes[0],union=total==union)


def compare(path,route):
    a = activity(path,route)
    _,messages,_,_ = read_activity(path)
    session, = [m for m in messages if m.name=='session']
    laps = [m for m in messages if m.name=='lap']
    return dict(**{k:a[k] for k in ('decoded','timer_s','timer_gps','max_gap_s','distance_m',
                                   'lap_inputs','summary_input','lap_check','finish','end_trace')},
                heart=inspect(path)['heart_summary'],bounds=bounds(session,laps),
                time_matches_last=session.timestamp==laps[-1].timestamp if laps else None,
                input_matches=[ids for t,ids in a['fixes']])


def review(run,out):
    reference = json.loads((ROOT/'center/test/report.json').read_text())
    gpx = run/'map.gpx'
    if digest(gpx)!=reference['gpx']:
        raise ValueError('请使用中心城区已核验的同一条 GPX')
    programs = {field:reference['programs'][field]['prg'] for field in FIELDS}
    route = list(next(tracks(gpx)))
    slots = [field+'-'+mode for mode in TIMES for field in FIELDS]
    out.mkdir(parents=True,exist_ok=True)
    memory = measure(run,slots,SECONDS,out)
    results,starts = {},[]
    for slot in slots:
        field,mode = slot.split('-')
        if (run/f'{slot}.sha256').read_text().splitlines()!=[
                programs[field]+'  /tmp/f.prg',reference['gpx']+'  /tmp/a.gpx']:
            raise ValueError(f'{slot} 模拟器内程序或输入文件与已核验版本不同')
        start,actions,stamps = read_schedule(run/f'{slot}.ui','field',plan=plan(mode),seconds=SECONDS)
        starts.append(start)
        row = compare(run/f'{slot}.fit',route)
        row.update(actions_ms=actions,memory=memory[slot])
        if field=='map':
            frame = screenshot(run,slot,240)
            frame.save(out/f'{slot}.png')
            row['frame_ms'] = stamps[240]
        results[slot] = row
    data = dict(gpx=reference['gpx'],programs=programs,seconds=SECONDS,
                start_spread_ms=max(starts)-min(starts),results=results)
    (out/'report.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
    return data


def demo(run,target):
    # 离线页只打包仓库已核对的第一轮模拟器文件，避免将个人活动嵌入演示。
    verified = ROOT/'summary/first'
    rows = json.loads((verified/'report.json').read_text())['results']
    samples = dict(summary=True)
    for mode,key in zip(TIMES,('no-lap','lap','far','both'),strict=True):
        fits = []
        for field in FIELDS:
            name = field+'-'+mode
            path = run/f'{name}.fit'
            raw = path.read_bytes()
            if sha256(raw).hexdigest()!=rows[name]['decoded']['sha256']:
                raise ValueError('演示只接受已核对的模拟器 FIT')
            fits.append(b64encode(raw).decode())
        image = b64encode((verified/f'map-{mode}.png').read_bytes()).decode()
        samples[key] = dict(fits=fits,image=image)
    template = Path(__file__).with_name('fit_mobile.html').read_text()
    target.write_text(template.replace('const examples = null;',f'const examples = {json.dumps(samples)};'))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--demo',type=Path)
    args = parser.parse_args()
    if args.demo:
        demo(args.run,args.demo)
    review(args.run,args.out)
