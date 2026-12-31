"""坐标相同、累计里程不同的两份合成 FIT，分别用地图和纯计时字段回放。"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.activity_fit import inspect
from tools.dwell import passages
from tools.paired_fields import paired_replay
from tools.fit_crosscheck import check
from tools.heart_replay import write_fixture
from tools.replay_gaps import playback

CASES = ('fixed','rising')
SOURCE = Path('docs/measurements/stationary/still.gpx')


def generate(folder):
    route = playback(SOURCE)
    points = [(x,y,100) for y,x in route]
    fixed = [0]
    for a,b in zip(route,route[1:]):
        fixed.append(fixed[-1]+2*(a!=b))
    write_fixture(points,folder/'fixed.fit',distances=fixed)
    write_fixture(points,folder/'rising.fit',distances=[2*i for i in range(len(route))])


def analyze(folder):
    with TemporaryDirectory() as tmp:
        generate(Path(tmp))
        expected = {key:(Path(tmp)/f'{key}.fit').read_bytes() for key in CASES}
    result = paired_replay(folder,expected,84,fit_route=playback(SOURCE))
    result['fixtures'] = {}
    for key in CASES:
        path = folder/f'{key}.fit'
        fit = inspect(path)
        cross = check(path)
        repeats = fit['repeated_positions']
        delta = 0 if key=='fixed' else 30
        if (cross['issues'] or cross['records']!=72 or fit['over_5s'] or
                [(r['start_s'],r['end_s'],r['recorded_delta_m']) for r in repeats]
                != [(11,26,delta),(38,53,delta)]):
            raise ValueError('合成输入没有复现预设的逐秒坐标与里程')
        result['fixtures'][key] = dict(crosscheck=cross, repeated_positions=repeats,
                                       distance_m=fit['distance_m'])
        for field, run in result['runs'][key].items():
            saved = inspect(folder/f'{key}-{field}.fit')
            run['fit']['repeated_positions'] = saved['repeated_positions']
            run['passages'] = passages(run.pop('matches'),(15,15))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--generate',action='store_true')
    args = parser.parse_args()
    if args.generate:
        generate(args.folder)
    else:
        print(json.dumps(analyze(args.folder),indent=2,ensure_ascii=False))


if __name__=='__main__':
    main()
