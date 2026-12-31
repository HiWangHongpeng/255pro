import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from tools.lap_report import reference_detail
from tools.reference_track import SECOND, compare, read, paired, section


def fix(t,lon=0):
    return SimpleNamespace(timestamp=t,position_lat=0,position_long=lon)


class ReferenceTrack(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'track.gpx'

    def write(self,stamps):
        text = ''.join(f'<trkpt lat="0" lon="{i*.00001}"><time>{s}</time></trkpt>'
                       for i,s in enumerate(stamps))
        self.path.write_text('<gpx xmlns="urn:test"><trk><trkseg>'+text+'</trkseg></trk></gpx>')

    def test_timezones(self):
        self.write(['1970-01-01T08:00:00+08:00','1970-01-01T00:00:01.250001Z',
                    '1969-12-31T19:00:02-05:00'])
        times,_,_ = read(self.path)
        self.assertEqual(times,[0,1250001,2000000])

    def test_invalid_input(self):
        first = '1970-01-01T00:00:00Z'
        for stamp in ['',first,'1970-01-01T08:00:00+08:00','1970-01-01T00:00:01',
                      '1969-12-31T23:59:59Z','1970-01-01T00:00:01+01:66']:
            self.write([first,stamp])
            with self.assertRaises(ValueError):
                read(self.path)
        self.write([first,'1970-01-01T00:00:01Z'])
        self.path.write_text(self.path.read_text().replace('lat="0"','lat="nan"'))
        with self.assertRaises(ValueError):
            read(self.path)
        self.path.write_text('bad')
        with self.assertRaises(ValueError):
            read(self.path)

    def test_strict_unique_match(self):
        times = [0,900000,1100000,2500000,3100000,3900000,5000000]
        points = [(0,0)]*len(times)
        data = paired(times,points,[fix(i*1000) for i in range(6)]+[fix(5000)],[(0,5000000)])
        # 1 秒有两处等距候选，2 秒相差正好半秒，5 秒存在重复 FIT 记录。
        self.assertEqual((data['matched'],data['fixes'],data['max_offset_ms']),(3,7,100))
        with self.assertRaises(ValueError):
            paired(times,points,[fix(9000)],[(0,10000000)])
        with self.assertRaises(ValueError):
            paired(
                [1100000,1900000],[(0,0)]*2,[fix(1000),fix(2000)],[(0,1000000),(2000000,3000000)])

    def test_no_bridging(self):
        windows = [(0,10*SECOND)]
        for t,segments,reason in [([1],[0],'insufficient'),([1,2,3,4,5],[0]*5,'sparse'),
                                  ([0,1,2,5,6,7,8,9,10],[0]*9,'sparse'),
                                  (range(11),[0]*4+[1]*7,'segment')]:
            track = [s*SECOND for s in t],[(0,0)]*len(t),segments
            data = section(track,0,10*SECOND,[0],windows)
            self.assertEqual(data['status'],reason)
            self.assertNotIn('path_m',data)
        result = section(track,0,10*SECOND,[0,7*SECOND],[(0,3*SECOND),(7*SECOND,10*SECOND)])
        self.assertEqual(result,dict(status='pause'))

    def test_fold_and_downsample(self):
        samples = range(2001)
        track = ([i*SECOND for i in samples],[(0,.001 if i==999 else 0) for i in samples],
                 [0]*len(samples))
        data = section(track,0,2000*SECOND,[0],[(0,2000*SECOND)])
        self.assertLessEqual(len(data['profile']),62)
        self.assertEqual(data['changes'],2)
        self.assertEqual(data['displacement_m'],0)
        self.assertGreater(data['farthest_m'],110)
        self.assertIn([999.,data['farthest_m']],data['profile'])

    def test_absolute_not_timer(self):
        self.write([f'1970-01-01T00:00:{t:02d}Z' for t in range(20)])
        windows = [(0,3000),(10000,19000)]
        fit = dict(position_gaps=[dict(start_s=1,end_s=16)],repeated_positions=[dict(start_s=11,end_s=18)])
        result = compare(self.path,[fix(1000),fix(11000),fix(18000)],windows,fit)
        gap,repeat = result['sections']
        self.assertEqual(gap['status'],'pause')
        self.assertEqual(repeat['samples'],8)
        self.assertEqual(repeat['changes'],7)
        self.assertEqual(len(result['issues']),2)
        self.assertNotIn('1970-',json.dumps(result))
        html = reference_detail(dict(reference=result))
        self.assertIn('跨暂停',html)
        self.assertIn('11 至 18 秒',html)
        self.assertEqual(html.count('<svg'),1)
        self.assertEqual(reference_detail({}),'')

    def test_ambiguous_simulator_endpoints(self):
        from unittest.mock import patch
        from tools.replay_gaps import single
        self.write([f'1970-01-01T00:00:0{i}Z' for i in range(9)])
        messages = [fix(0),fix(8000)]
        for row in messages:
            row.name = 'record'
        with patch('tools.replay_gaps.inspect') as inspect,patch('tools.replay_gaps.playback') as playback, \
                patch('tools.replay_gaps.read_activity') as decode:
            playback.return_value = [(0,0)]*9
            decode.return_value = (0,messages,[],[(0,8000)])
            inspect.return_value = dict(timer_gps=2,position_gaps=[dict(start_s=0,end_s=8,paused_s=0)])
            gap, = single(self.path,self.path)['intervals']
            self.assertEqual(gap['possible_changes'],[])
            self.assertEqual(gap['gap']['input_motion']['pairs'],16)
            playback.return_value[4] = (0,.01)
            gap, = single(self.path,self.path)['intervals']
            self.assertEqual(gap['possible_changes'],[4,5])
            self.assertEqual(gap['gap']['input_motion']['changed_s'],[2,2])

    def test_historical_runs(self):
        docs = Path('docs/measurements')
        tempo = json.loads((docs/'tempo/report.json').read_text())
        cross = json.loads((docs/'crossing/report.json').read_text())
        for key,tag,changes in [('A','fast-map',[]),('B','slow-map',[6]),('cross',None,None)]:
            r = json.loads((docs/'reference'/f'{key}.json').read_text())
            run = tempo['runs'][tag] if tag else cross
            self.assertEqual(r['gpx_sha256'],run['gpx'])
            self.assertEqual(r['fit_sha256'],(run['activity'] if tag else cross['fit'])['decoded']['sha256'])
            row, = r['intervals']
            self.assertEqual(row['possible_changes'],changes)
            m = row['gap']['input_motion']
            if changes is None:
                self.assertIsNone(m)
            else:
                self.assertEqual(m['changed_s'],[len(changes)]*2)
                self.assertEqual(m['peak_step_m'],[146.26 if changes else 0]*2)

    def test_synthetic_run(self):
        d = json.loads(Path('docs/measurements/reference/long.json').read_text())
        self.assertEqual((d['timer_s'],d['elapsed_s'],d['distance_m']),(36000,36010,50000))
        ref = d['reference']
        self.assertEqual(ref['alignment']['matched'],35942)
        gap,repeat = ref['sections']
        self.assertEqual((gap['fit_displacement_m'],gap['displacement_m']),(0,0))
        self.assertEqual((gap['farthest_m'],gap['path_m']),(41.62,83.24))
        self.assertEqual((repeat['fit_displacement_m'],repeat['displacement_m']),(0,24.97))
        self.assertEqual(len(ref['issues']),2)
        self.assertTrue(set(ref['issues']).issubset(d['review']))
