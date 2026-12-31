"""北京全市四米矢量版的分块接缝、手表编码、内存预算及屏幕匹配。"""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image,ImageDraw

from tools.beijing_vector import (COLS,ROWS,SIDE,GRID,Encoder,decode,render_bytes,
                                   parts,paginate,index,fingerprint,LIMIT)
from tools.beijing_trial import playback,full_point
from tools.beijing_trial import score as match


def absolute(key,point):
    return key%COLS*SIDE+point[0],key//COLS*SIDE+point[1]


class VectorTest(TestCase):
    def test_crossing(self):
        for a,b in [((0,0),(255,255)),((255,255),(255,0)),((256,256),(254,254)),
                    ((200,799),(799,10)),((510,500),(510,600))]:
            seq=list(parts([a,b]))
            self.assertEqual(absolute(seq[0][0],seq[0][1][0]),a)
            self.assertEqual(absolute(seq[-1][0],seq[-1][1][-1]),b)
            for (k,p),(l,q) in zip(seq,seq[1:]):
                self.assertEqual(absolute(k,p[-1]),absolute(l,q[0]))

    def test_random_walk(self):
        r=Random(20)
        points=[(r.randrange(5000),r.randrange(5000)) for _ in range(90)]
        end=points[0]
        for key,run in parts(points):
            self.assertEqual(end,absolute(key,run[0]))
            self.assertTrue(all(0<=v<=255 for p in run for v in p))
            end=absolute(key,run[-1])
        self.assertEqual(end,points[-1])

    def test_full_line(self):
        line=[(i%180,i//180) for i in range(710)]
        enc=Encoder([0])
        enc.add(4,line)
        encoded=enc.tiles[0]
        runs=list(decode(encoded))
        self.assertEqual([len(run) for _,run in runs],[255,255,202])
        self.assertEqual([line[0]]+[p for _,run in runs for p in run[1:]],line)
        self.assertEqual(enc.segments[4],709)

    def test_bounds_and_invalid(self):
        enc=Encoder([0])
        enc.add(3,[(1,1),(1,1),(24,20),(12,0)])
        self.assertEqual(render_bytes(enc.tiles[0]),bytes([3,3,1,0,24,20,1,1,24,20,12,0]))
        self.assertEqual(render_bytes(b''),b'')
        for data in (b'X',bytes([0,2,2,3,4,5]),bytes([2,1,1,2]),bytes([4,3,3,4])):
            with self.assertRaises(ValueError):
                render_bytes(data)

    def test_pages_and_gaps(self):
        records=paginate({17:'-',18:'x'*(LIMIT-1),19:'a',22:'c'})
        self.assertEqual(list(records),[17,19,22])
        self.assertEqual(records[17][0],'-')
        code=index(records)
        self.assertIn('if (key<17)',code)
        self.assertIn('[Rez.JsonData.v19,key-19]',code)
        for bad in ({1:'a'*(LIMIT+1)}, {}, {k*2:'a' for k in range(1901)}):
            with self.assertRaises(ValueError):
                paginate(bad)
        self.assertEqual(len(paginate({k:'a' for k in range(49)})),2)

    def test_track_and_stress(self):
        self.assertNotEqual(playback('full'),playback('sites'))
        self.assertEqual(GRID.point(*full_point(48)),(28*768,43*768))
        self.assertLess(GRID.point(*full_point(33))[0],28*768)
        self.assertGreater(GRID.point(*full_point(70))[0],28*768)
        self.assertLess(max(COLS,ROWS)*SIDE,65536)
        for x,y in [(36853,26661),(21612,33153),(COLS*SIDE-1,ROWS*SIDE-1)]:
            code=(y<<16)|x
            if code>=2**31:
                code-=2**32
            self.assertEqual((code&65535,(code>>16)&65535),(x,y))

    def test_checksum(self):
        with TemporaryDirectory() as d:
            f=Path(d)/'raw'
            f.mkdir()
            tile=f/'12.bin'
            tile.write_bytes(b'aaa')
            orig=fingerprint(f.parent)
            other=tile.rename(f/'13.bin')
            self.assertNotEqual(orig,fingerprint(f.parent))
            other.rename(tile)
            tile.write_bytes(b'aab')
            self.assertNotEqual(orig,fingerprint(f.parent))

    def test_bidirectional(self):
        def view(y,color='white',extra=False):
            img=Image.new('RGB',(260,260))
            draw=ImageDraw.Draw(img)
            draw.line((30,y,230,y),color)
            if extra:
                draw.line((30,y+15,230,y+15),color)
            return img
        self.assertEqual(match(view(85),view(85)),1)
        self.assertEqual(match(view(85),view(86)),0)
        self.assertEqual(match(view(85),view(88)),0)
        self.assertEqual(match(view(85),view(85,'green')),0)
        self.assertLess(match(view(85),view(85,extra=True)),.6)
        self.assertLess(match(view(85,extra=True),view(85)),.6)


class FullMap(TestCase):
    root=Path('docs/measurements/beijing')

    def test_same_extent_and_inputs(self):
        import json
        from tools.beijing import Grid
        from tools.beijing_hd import Detail
        self.assertEqual((Grid(4).side,Grid(12).side),(768,256))
        full=json.loads((self.root/'full/report.json').read_text())
        old=json.loads((self.root/'standard/report.json').read_text())
        for key in ('west','east','south','north','cols','rows','tiles','dem','polygon','pbf'):
            self.assertEqual(full[key],old[key])
        self.assertEqual(full['tile_size']*full['mpp'],old['tile_size']*old['mpp'])
        self.assertEqual(sum(full['pixels'].values()),9*sum(old['pixels'].values()))
        self.assertLessEqual(full['tiles']+1,2047)
        self.assertEqual(full['dem']['interval_m'],40)
        self.assertFalse(Detail().includes(*full_point(84)))
        self.assertGreater(Grid(4).point(*full_point(84))[0],32767)

    def test_full_counts(self):
        import json
        from tools.beijing_detail import measure
        a,b=(117.115,40.142),(117.11502,40.142)
        self.assertEqual(measure([(4,[a,b])])['trails']['pairs'],0)
        row=measure([(4,[a,b])],full=True)['trails']
        self.assertEqual(row['pairs'],1)
        self.assertEqual(row['standard'],row['hd'])
        data=json.loads((self.root/'full/detail.json').read_text())
        self.assertEqual(data['pbf'],json.loads((self.root/'full/report.json').read_text())['pbf'])
        for c in data['counts'].values():
            self.assertTrue(c['full']<c['hd']<c['standard']<c['lite']<c['pairs'])

    def test_failure_evidence(self):
        import json
        folder=self.root/'vector'
        small,merged=[json.loads((folder/name).read_text()) for name in ('small-pages.json','combined.json')]
        self.assertEqual(small['sha256'],merged['sha256'])
        self.assertEqual(small['render_bytes'],merged['render_bytes'])
        self.assertLess(merged['pages'],small['pages'])
        self.assertIn('Out Of Memory Error',(folder/'oom.txt').read_text())
        self.assertIn('Watchdog Tripped Error',(folder/'watchdog.txt').read_text())

    def test_simulator_rounding(self):
        from tools.beijing_trial import simulated_pixel
        from tools.beijing import Grid
        grid=Grid(4)
        for t,raw,watch in [
            (5,(20018,30473),(20018,30473)),
            (12,(21547,33022),(21548,33023)),
            (19,(16193,23588),(16192,23588))
        ]:
            self.assertEqual(grid.point(*full_point(t)),raw)
            self.assertEqual(simulated_pixel(grid,*full_point(t)),watch)

    def test_full_replay(self):
        import json
        folder=self.root/'full'
        a,b=[json.loads((run/'trial.json').read_text()) for run in (folder,folder/'crossing')]
        self.assertEqual((a['iq'],a['prg']),(b['iq'],b['prg']))
        self.assertEqual((len(a['sites']),len(b['sites'])),(18,3))
        for r in (a,b):
            self.assertTrue(all(site['match']>=.90 and site['red'] for site in r['sites']))
            self.assertEqual(r['missing_red'],[])
            self.assertEqual(r['memory']['samples'],384)
            self.assertEqual(r['memory']['unknown'],0)
            self.assertTrue(r['fit']['crc'] and r['decoded']['timing_agrees'])
            self.assertEqual(r['decoded']['pauses'],1)
            self.assertEqual(len(r['decoded']['actions']['manual']),1)
            self.assertFalse(r['decoded']['issues'])
        self.assertEqual(b['seam']['confirmed'],len(b['seam']['samples']))
        self.assertTrue(b['seam']['crosses'] and b['seam']['end_trace'])
        self.assertFalse(b['seam']['backwards'])
        self.assertGreater(b['east_trace'],5)
        self.assertGreaterEqual(b['east_match'],.9)
