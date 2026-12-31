from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zlib

from tools.stop_trial import EXTENDED, capture_summary, compare_tail, inputs, reference_span, schedule


def run_data(ids, record=48, lap=57):
    return dict(indices=dict(record=record, lap=lap),
                timer_segments=[dict(start_s=0,end_s=34),dict(start_s=43,end_s=75)],
                operations=dict(missing=[], extra=[]),
                fixes=[(25,25),*[(n,n) for n in ids]])


class TailTests(unittest.TestCase):
    def test_same_span_without_fixes(self):
        result = compare_tail(run_data([43,48]),run_data([44,48,59,63]))
        self.assertEqual(result,dict(status='skipped', record=48, lap=57, through_lap=[],
                                     next_after_lap=59, intervals_s=[11], max_gap_s=11))

    def test_same_endpoint_and_fixed_span(self):
        early = run_data([48,58],record=58,lap=58)
        self.assertEqual(compare_tail(early,run_data([48,61]))['status'],'same_endpoint')
        self.assertEqual(reference_span(early)['elapsed_s'],10)
        self.assertEqual(reference_span(run_data([48,51,58]))['interior'],[51])
        self.assertIsNone(reference_span(run_data([47,58])))

    def test_lap_endpoint_included(self):
        result = compare_tail(run_data([44,48]),run_data([48,54,57,60]))
        self.assertEqual(result['status'],'sampled')
        self.assertEqual(result['through_lap'],[54,57])
        self.assertEqual(result['intervals_s'],[6,3,3])

    def test_reject_unmatched_or_incomplete(self):
        for late in ([47,59],[48,57],[48,48,58],[48,53,49,60],[]):
            self.assertEqual(compare_tail(run_data([48]),run_data(late))['status'],'unresolved')
        for key in ('missing','extra','order_conflicts'):
            late = run_data([48,60])
            late['operations'][key] = ['error']
            self.assertEqual(compare_tail(run_data([48]),late)['status'],'unresolved')
        for early in (run_data([48],lap=None),run_data([49]),run_data([48],lap=47)):
            self.assertEqual(compare_tail(early,run_data([48,60]))['status'],'unresolved')
        late = run_data([48,56,60])
        late['fixes'][2] = (56,None)
        self.assertEqual(compare_tail(run_data([48]),late)['status'],'unresolved')

    def test_simulator_files(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'early.txt').write_text('55')
            self.assertEqual(schedule(root),{'early':55,'late':75})
            (root/'early.txt').write_text('75')
            with self.assertRaisesRegex(ValueError,'只支持'):
                schedule(root)
            sample = root/'early-map'
            sample.mkdir()
            log = sample.with_suffix('.sha256')
            log.write_text('a'*64+'  /tmp/f.prg\n'+EXTENDED+'  /tmp/a.gpx\n')
            self.assertEqual(inputs(root,sample.name),'a'*64)
            log.write_text(log.read_text().replace(EXTENDED,'b'*64))
            with self.assertRaisesRegex(ValueError,'输入校验'):
                inputs(root,sample.name)
            (sample/'memory.z').write_bytes(zlib.compress(bytes(4*190*26*4)))
            (sample/'stamps.json').write_text('[125,375,625,875]')
            times, images = capture_summary(root,sample.name,1)
            self.assertEqual(times[-1],875)
            self.assertEqual(len(images),4)
            self.assertEqual(images[2].size,(190,26))
            (sample/'stamps.json').write_text('[125,375,225,875]')
            with self.assertRaisesRegex(ValueError,'采样时间'):
                capture_summary(root,sample.name,1)


class ArchivedRuns(unittest.TestCase):
    def test_replay_evidence(self):
        import json
        folder = Path('docs/measurements/stop')
        seen = set()
        for n in (59,55):
            data = json.loads((folder/f'{n}.json').read_text())
            samples = json.loads((folder/f'{n}.samples.json').read_text())
            self.assertEqual(data['input_sha256'],EXTENDED)
            self.assertEqual(data['stops'],{'early':n,'late':75})
            self.assertEqual(len(set(data['programs'].values())),2)
            for key,trial in data['trials'].items():
                with self.subTest(early=n,key=key):
                    seen.add(trial['decoded']['sha256'])
                    self.assertEqual(len(samples[key]),4*data['stops'][key.split('-')[0]])
                    self.assertEqual(reference_span(trial),data['span_48_58'][key])
                    self.assertEqual(trial['matched'],trial['timer_gps'])
                    ops = trial['operations']
                    if n == 55 and key == 'early-control':
                        # 33.999 秒到 36 秒超过 2 秒容差，不能按整秒舍入后算作通过。
                        self.assertEqual(len(ops['matched']),3)
                        self.assertEqual(ops['missing'],[dict(kind='pause',observed_s=33.999)])
                        self.assertEqual(ops['extra'],[dict(kind='pause',fit_s=36)])
                        self.assertEqual(data['pairs']['control']['status'],'unresolved')
                    else:
                        self.assertEqual(len(ops['matched']),4)
                    if n == 59 or key.startswith('late'):
                        span = data['span_48_58'][key]
                        self.assertEqual(span['interior'],[])
                        self.assertIn(span['elapsed_s'],[10,11])
                    self.assertEqual(trial['finish']['first_lap_to_session_m'],0)
                    self.assertGreater(trial['finish']['lap_to_session_m'],30)
            for field,pair in data['pairs'].items():
                self.assertEqual(compare_tail(data['trials']['early-'+field],
                                              data['trials']['late-'+field]),pair)
        self.assertEqual(len(seen),8)
