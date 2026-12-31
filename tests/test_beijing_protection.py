"""双层图的资源完整性、故障隔离和边界回退。"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image
from PIL.ImageColor import getrgb
from tools.beijing import Grid,SIZE,COLORS
from tools.beijing_hd import Detail,SIDE,OFFSET
from tools.beijing_resources import module,check
from tools.beijing_fault import MISSING,BROKEN,inject
from tools.beijing_trial import SITES


class Resources(TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.tiles=self.base/'tiles'
        self.tiles.mkdir()
        self.src=self.base/'generated'/'Beijing.mc'
        self.src.parent.mkdir()
        g=Grid(12)
        self.src.write_text(module(g,g.cols,g.rows,SIZE,[0,1]))
        self.xml=self.tiles/'bitmaps.xml'
        self.xml.write_text('<drawables><bitmap id="b0" filename="b0.png"/>'
                            '<bitmap id="b1" filename="b1.png"/></drawables>')
        self.palette=[v for color in COLORS for v in getrgb(color)]
        for key in (0,1):
            im=Image.new('P',(SIZE,SIZE),key)
            im.putpalette(self.palette)
            im.save(self.tiles/f'b{key}.png',bits=4)
        self.info=dict(cols=g.cols,rows=g.rows,mpp=12,palette=COLORS,tile_size=SIZE,
                       interior_tiles=2,tiles=2)
        self.info['resource_sha256']=check(self.base,self.info)

    def test_reused_map(self):
        (self.base/'report.json').write_text(json.dumps(self.info))
        self.assertEqual(check(self.base),self.info['resource_sha256'])
        a,b=self.tiles/'b0.png',self.tiles/'b1.png'
        raw=a.read_bytes()
        a.write_bytes(b.read_bytes())
        b.write_bytes(raw)
        with self.assertRaisesRegex(ValueError,'被改动'):
            check(self.base)

    def test_file_problems(self):
        f=self.tiles/'b0.png'
        f.unlink()
        with self.assertRaisesRegex(ValueError,'b0.png'):
            check(self.base,self.info)
        f.write_bytes(b'not a PNG')
        with self.assertRaisesRegex(ValueError,'b0.png'):
            check(self.base,self.info)
        Image.new('P',(SIZE,1)).save(f)
        with self.assertRaisesRegex(ValueError,'尺寸'):
            check(self.base,self.info)
        im=Image.new('P',(SIZE,SIZE))
        im.putpalette(list(reversed(self.palette)))
        im.save(f)
        with self.assertRaisesRegex(ValueError,'颜色'):
            check(self.base,self.info)

    def test_wrong_index(self):
        xml=self.xml.read_text()
        for bad in (xml.replace('b0','b1'),xml.replace('b1.png','b0.png')):
            self.xml.write_text(bad)
            with self.assertRaises(ValueError):
                check(self.base,self.info)
        self.xml.write_text(xml)
        self.src.write_text(self.src.read_text().replace('b0;', 'b1;'))
        with self.assertRaisesRegex(ValueError,'查找'):
            check(self.base,self.info)

    def test_fault_targets(self):
        # 第一个故障必须落在增强图的邻块，第二个落在全市图的邻块。
        def keys(i,detail=False):
            _,lon,lat=SITES[i]
            x,y=(Detail() if detail else Grid(12)).point(lon,lat)
            def resource(a,b):
                return a+41*b+(OFFSET if detail else 0)
            visible={resource(a,b) for a in range((x-130)//SIDE,(x+129)//SIDE+1)
                     for b in range((y-130)//SIDE,(y+129)//SIDE+1)}
            return resource(x//SIDE,y//SIDE),visible
        for i,k in enumerate((*MISSING,BROKEN)):
            index=(1,2,3,5)[i]
            center,visible=keys(index,i==0)
            self.assertIn(k,visible)
            self.assertEqual(k==center,i>=2)
            for prev in range(index):
                self.assertNotIn(k,keys(prev,i==0)[1])
        self.assertNotIn(MISSING[0],keys(-1,True)[1])
        source=module(Grid(12),41,42,SIDE,[*MISSING,BROKEN],detail=Detail())
        probe=inject(source)
        self.assertNotIn('SIM_FAULT',source)
        self.assertEqual(probe.count('SIM_FAULT'),4)
        self.assertEqual(probe.count('throw new'),1)
        for bad in (probe,self.src.read_text(),source.replace('b1163;', 'b1164;')):
            with self.assertRaises(ValueError):
                inject(bad)


class FaultEvidence(TestCase):
    folder=Path('docs/measurements/beijing/protection')

    def test_saved_evidence(self):
        from tools.beijing_fault_report import render,STAGES
        from tools.beijing_fault import read_label
        html=render(self.folder)
        self.assertEqual(html.count('data:image/png;base64,'),2*len(STAGES))
        self.assertNotIn('<script',html)
        report=json.loads((self.folder/'report.json').read_text())
        for i,row in enumerate(report['sites'][1:],1):
            with Image.open(self.folder/f'fault-{i:02}.png') as img:
                self.assertEqual(row['fault']['label'],read_label(img,i in (1,2,4)))

    def test_reject_incomplete_evidence(self):
        from tools.beijing_fault import verify
        for change in (
            lambda r:r['sites'].pop(),
            lambda r:r['fault']['log'].pop(),
            lambda r:r['sites'][1]['fault'].update(label='MAP EDGE'),
            lambda r:r['sites'][3]['fault'].update(red=True),
            lambda r:r['sites'][4]['fault'].update(match=0.1),
            lambda r:r['fallback'].update(resumed_clocks=1),
            lambda r:r['fault']['memory'].update(samples=12),
            lambda r:r['fault']['decoded'].update(pauses=0),
            lambda r:r['map']['fit'].update(crc=False),
        ):
            report=json.loads((self.folder/'report.json').read_text())
            change(report)
            with self.assertRaises(ValueError):
                verify(report)


class PixelDetail(TestCase):
    def test_pixel_pairs(self):
        from tools.beijing_detail import measure
        a,b=(116.4,39.91),(116.40008,39.91)
        outside=(117.5,39.91)
        report=measure([(4,[a,a,b]),(4,[a,outside,b]),(1,[a,b]),(5,[a,b])])
        for row in report.values():
            self.assertEqual(row['pairs'],1)
            self.assertEqual(row['standard'],1)
            self.assertEqual(row['hd'],0)
            self.assertEqual(row['recovered'],1)

    def test_source_matches_release(self):
        folder=Path('docs/measurements/beijing/protected-release')
        source=json.loads((folder/'report.json').read_text())
        counts=json.loads((folder/'detail.json').read_text())
        self.assertEqual(counts['pbf'],source['pbf'])
        self.assertEqual(source['resource_sha256'],json.loads((FaultEvidence.folder/'report.json').read_text())['resources'])
        for row in counts['counts'].values():
            self.assertTrue(0<row['hd']<row['standard']<row['lite']<=row['pairs'])
            self.assertTrue(row['standard']-row['hd']<=row['recovered']<=row['standard'])
