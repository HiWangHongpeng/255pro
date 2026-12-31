import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from bundle import PROJECT
from tools.nav_trials import export
from tools.west51 import MANIFEST,join,usable
from tools.west_review import timeline,verify
from tools.west_trial import trajectory

ROOT=PROJECT/'docs/measurements/beijing/west51'


def read(key):
    return json.loads((ROOT/(key+'.json')).read_text())


class West(unittest.TestCase):
    def test_reverse_and_split(self):
        a,b,c,d=[(x,x+1,39) for x in range(4)]
        ways={21:[a,b,c],22:[d,c]}
        self.assertEqual(join([[21,1,2],[22,2,3]],ways),[b,c,d])
        self.assertEqual(join([[22,3,2],[21,2,0]],ways),[d,c,b,a])
        for legs in ([],[[21,0,1],[22,2,3]],[[21,0,2],[21,2,1]],
                     [[21,0,0]],[[21,1,3]],[[23,1,2]]):
            with self.assertRaises(ValueError):
                join(legs,ways)
        with self.assertRaises(ValueError):
            join([[21,0,2],[22,2,3]],{21:[a,b,c],22:[(2,10,39),d]})

    def test_access(self):
        self.assertTrue(usable(dict(highway='track')))
        for extra in (dict(foot='no'),dict(access='private'),dict(highway='motorway'),
                      {'foot:conditional':'no @ (winter)'},dict(sac_scale='alpine_hiking'),
                      dict(trail_visibility='bad'),dict(area='yes'),{'oneway:foot':'yes'}):
            self.assertFalse(usable({'highway':'path',**extra}))

    def test_reject_wrong_sample(self):
        with TemporaryDirectory() as tmp:
            f=Path(tmp)/'sample.gpx'
            f.write_text('<gpx/>')
            with self.assertRaises(ValueError):
                export(f,Path(tmp)/'sites.mc',west=True)
            with self.assertRaises(ValueError):
                trajectory(f,33200)

    def test_display(self):
        keys=list(range(206))
        keys[13]=keys[12]
        rows=[[i,1000*i+250,[i]] for i in range(200) if i!=15]
        rows.insert(4,[4,4400,[12,13]])
        rows.append([200,200000,[10]])
        d=timeline(rows,keys)
        self.assertEqual((d['eligible'],d['matched'],d['missing']),(192,191,[15]))
        self.assertEqual(d['p95_ms'],250)
        self.assertEqual(d['backwards'],[[199,10]])
        self.assertIsNone(timeline(rows[:150],keys)['p95_ms'])

    def test_segments(self):
        route=read('route')
        manifest=json.loads(MANIFEST.read_text())
        self.assertEqual(route['legs'],len(manifest['legs']))
        self.assertEqual(sum(route['ways'].values()),len({x[0] for x in manifest['legs']}))
        self.assertEqual(route['points'],manifest['nodes'])
        self.assertGreater(route['sphere_m'],50000)
        meta=read('small')
        self.assertEqual(meta['inputs']['beijing.osm.pbf'],manifest['pbf'])
        self.assertEqual(meta['gpx'],manifest['gpx'])
        self.assertEqual(meta['navigation']['checked_points'],route['points'])
        self.assertLess(meta['navigation']['max_error_m'],1)
        self.assertEqual(meta['coverage']['verified_tiles'],598)
        self.assertEqual(meta['coverage']['junctions']['missing_segments'],0)
        self.assertEqual(len(meta['elevation']['climbs']),23)
        self.assertEqual(meta['elevation']['ascent_m'],3972)

    def test_clock(self):
        log=(ROOT/'navigation.txt').read_text()
        self.assertEqual(log.count('CLOCK fixes=36001 pages=306 alarms=0 ambiguous=0 jumps=0'),2)
        self.assertEqual(log.count('out=15 back=10 loss=ok'),20)
        for num in (20,15):
            self.assertIn(f'PASSED (passed={num}, failed=0, errors=0)',log)

    def test_screen_match(self):
        original=read('original/frames')
        final=read('frames')
        self.assertEqual(len(final),800)
        self.assertEqual(len(original),len(final))
        for a,b in zip(original,final):
            self.assertEqual(a[:2]+a[4:],b[:2]+b[4:])
            if a[2]:
                self.assertEqual(a[2],b[2])
        self.assertEqual(sum(bool(r[2]) for r in original[16:]),528)
        self.assertTrue(all(r[2] and r[3]>=.9 for r in final[16:]))
        actual=timeline(final,list(range(206)))
        self.assertEqual(actual,read('report')['map']['screen']['delay'])
        self.assertEqual((actual['eligible'],actual['matched']),(194,184))
        self.assertIsNone(actual['p95_ms'])

    def test_saved(self):
        a,b,r=map(read,['city','small','report'])
        verify(r)
        self.assertEqual(r['route'],read('route')['gpx'])
        for meta,key,iq in [(a,'map','iq'),(b,'small','small_iq')]:
            self.assertEqual(meta['gpx'],r['route'])
            self.assertEqual(meta['beta']['sha256'],r[iq])
            self.assertEqual(meta['programs']['field.prg']['sha256'],r[key]['prg'])
        self.assertEqual(a['basemap']['interval_m'],20)
        self.assertEqual(a['basemap']['tiles'],1947)
        self.assertEqual(a['inputs'],b['inputs'])
        self.assertEqual(a['elevation'],b['elevation'])
        self.assertEqual(r['map']['screen']['changes'],[21,97,150,153])
