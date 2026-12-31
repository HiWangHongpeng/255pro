import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.hill_trials import fetch
from prepare import gpx_profile
from bundle import digest


class HeightChecks(unittest.TestCase):
    def check(self,z,estimates):
        with TemporaryDirectory() as tmp:
            gpx = Path(tmp)/'route.gpx'
            points = [(i*.001,0) for i in range(len(z))]
            body = ''.join(f'<rtept lon="{x}" lat="0"><ele>{h}</ele></rtept>'
                           for (x,_),h in zip(points,z))
            gpx.write_text('<gpx xmlns="urn:test"><rte>'+body+'</rte></gpx>')
            return gpx_profile(gpx,points,(0,0,27830,27830),estimates)

    def test_elevation_conflicts(self):
        result = self.check([0,100,200,300,400],[400,300,200,100])
        self.assertEqual(result['status'],'within')
        result = self.check([0,100,200,300,400],[400,300,150,50])
        self.assertEqual(result['outside_percent'],[50,75])
        for values,reason in [([0,0],'constant'),([1,''],'incomplete'),
                              ([0,float('nan')],'invalid'),([100,-32768],'invalid')]:
            self.assertEqual(self.check(values,[0]*4),dict(status=reason))

    def test_pinned_files(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'test'
            with self.assertRaisesRegex(ValueError,'缺失'):
                fetch(path,'invalid','',True)
            path.write_bytes(b'example')
            expected = digest(path)
            fetch(path,'invalid',expected,True)
            path.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'校验失败'):
                fetch(path,'invalid',expected,True)

    def test_archived_values(self):
        root = Path(__file__).resolve().parents[1]
        samples = json.loads((root/'tools/hill_samples.json').read_text())
        checks = json.loads((root/'docs/measurements/hill-checks.json').read_text())
        self.assertEqual(set(samples),set(checks))
        self.assertEqual(len(set(s['tile'] for s in samples.values())),4)
        for name,row in checks.items():
            for source in ('copernicus','gpx_profile'):
                data = row[source]
                self.assertEqual(data['gpx'],samples[name]['sha256']['route.gpx'])
                self.assertFalse(data['low_relief'])
                self.assertEqual([c['percent'] for c in data['checks']],[0,25,50,75])
                for c in data['checks']:
                    expected = abs(c['estimate_m']-c['reference_m'])<=max(30,c['reference_m']*.1)
                    self.assertEqual(c['within'],expected)
            self.assertTrue(row['copernicus']['within_all'])
            self.assertEqual(row['gpx_profile']['within_all'],name=='fuji')

    def test_warnings_only_on_affected_reports(self):
        from bundle import summary
        report = dict(distance_m=1000,corridor_m=250,tiles=12,programs={},
                      layers=dict(contour=10,road=2,trail=3),coverage=dict(probes=120),
                      elevation=dict(ascent_m=120,low_relief=False,climbs=[]))
        original = summary(report)
        self.assertEqual(original,summary(dict(report,gpx_profile=dict(status='within'))))
        self.assertIn('无法交叉核对',summary(dict(report,gpx_profile=dict(status='constant'))))
        text = summary(dict(report,gpx_profile=dict(status='different',outside_percent=[25,75])))
        self.assertIn('25%、75%',text)
        self.assertIn('预计爬升 120 米',text)
