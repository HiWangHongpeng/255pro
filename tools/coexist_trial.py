"""在香港起点做四组地图与纯计时对照，按逐秒输入点序核对 FIT 长间隔。"""
import argparse
import json
from pathlib import Path

from bundle import digest,verify_archive,verify_copy
from maps import tracks
from tools.activity_fit import inspect
from tools.edge_trial import EDGE_SHA,SAMPLE,SCHEDULE,footprint,recorded_coverage
from tools.fit_crosscheck import check
from tools.outdoor import compare_actions
from tools.replay_gaps import classify,playback,report

SCENARIOS = ('interrupted','pause','continuous','repeat')
FIELDS = ('map','control')


def pair(folder,scenario,route,inside):
    stalls = [(68,78)] if scenario=='interrupted' else []
    schedule = SCHEDULE[-1:] if scenario=='continuous' else SCHEDULE
    if scenario=='repeat':
        # 主机按整秒记录。第四轮启动指令在第 1 秒发出，恢复输入在第 79 秒。
        schedule = [('pause',22),('resume',32),('manual',60),('stop',114)]
        stalls = [(67,78)]
    expected = [dict(kind=k,at_s=t) for k,t in schedule]
    runs = {}
    results = {}
    for name in FIELDS:
        fit = folder/f'{scenario}-{name}.fit'
        decoded = check(fit)
        summary = inspect(fit,losses=stalls)
        actions = compare_actions(expected,summary['timeline']['actions'])
        if (actions['missing'] or actions['extra'] or decoded['issues']
                or abs(summary['elapsed_s']-schedule[-1][1])>2):
            raise ValueError(f'{fit.name} 计时或操作不符合试验安排')
        # 先确认所有坐标及图外折返，再用唯一点序做跨组比较。
        recorded_coverage(fit,inside,route,stalls)
        run = report(fit,route,timeline=True,stalls=stalls)
        runs[name] = run
        results[name] = dict(decoded=decoded,operations=actions,fixes=run['fixes'],matched=run['matched'],
                             **{k:summary[k] for k in ('timer_s','distance_m','timer_gps',
                                'recording_seconds','lap_check','gap_context')})
    for name,other in (FIELDS,FIELDS[::-1]):
        results[name]['comparison'] = classify(runs[name],runs[other])
    return results


def review(folder,source):
    archive = folder/'FR255-Pro.zip'
    spec = verify_archive(archive,source)
    if (spec['gpx']!=SAMPLE or spec['scale_m']!=4 or spec['corridor_m']!=250
            or verify_copy(spec,folder/'map.prg')!='field.prg'):
        raise ValueError('需要香港路线的原包和同一份普通数据字段')
    count,inside = footprint(next(tracks(source)),250)
    if count!=spec['tiles']:
        raise ValueError('已打包的地图范围不符')
    control = digest(folder/'control.prg')
    if control in [v['sha256'] for v in spec['programs'].values()]:
        raise ValueError('纯计时对照不能复用地图程序')
    gpx = folder/'edge.gpx'
    if digest(gpx)!=EDGE_SHA:
        raise ValueError('回放 GPX 与离图试验不符')
    files = [folder/f'{s}-{n}.fit' for s in SCENARIOS for n in FIELDS]
    if len({digest(f) for f in files})!=len(files):
        raise ValueError('不能复用同一份 FIT')
    route = playback(gpx)
    return dict(archive=digest(archive),map_sha256=digest(folder/'map.prg'),
                control_sha256=control,gpx=EDGE_SHA,
                trials={s:pair(folder,s,route,inside) for s in SCENARIOS})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.folder,Path('build/hk/route.gpx')),ensure_ascii=False,indent=2))
