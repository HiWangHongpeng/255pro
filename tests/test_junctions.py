from pathlib import Path
import tempfile
import unittest

from maps import pack, roads, simplify
from tools.check_junctions import audit, verify


class RoadJunctions(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.osm = Path(folder.name)/'ways.osm'

    def write(self, points, ways):
        nodes = ''.join(f'<node id="{k}" lon="{x}" lat="{-y}"/>' for k,(x,y) in points.items())
        parts = []
        for kind, ids in ways:
            refs = ''.join(f'<nd ref="{key}"/>' for key in ids)
            parts.append(f'<way>{refs}<tag k="highway" v="{kind}"/></way>')
        self.osm.write_text('<osm>'+nodes+''.join(parts)+'</osm>')

    def test_shallow_bend_meets_trail(self):
        # 中点距直线仅一像素，整条简化原本会删除它。相接的山径需保留同一端点。
        self.write({1:(10,20),2:(20,19),3:(30,20),4:(20,8)},
                   [('service',[1,2,3]),('path',[2,4])])
        self.assertEqual(list(roads(self.osm)),[
            (1,[(10,-20),(20,-19)]),(1,[(20,-19),(30,-20)]),(2,[(20,-19),(20,-8)])])
        old = {(2,2):[pack(1,[10,20,30,20]),pack(2,[20,19,20,8])]}
        new = {(2,2):[pack(1,[10,20,20,19]),pack(1,[20,19,30,20]),pack(2,[20,19,20,8])]}
        params = (0,0,1,1)
        self.assertEqual(audit(self.osm,params,old)['joined'],0)
        with self.assertRaisesRegex(ValueError,'岔路缺少 2'):
            verify(self.osm,params,old)
        self.assertEqual(verify(self.osm,params,new),
                         dict(interior=1,eligible=1,joined=1,first_segments=3,missing_segments=0))
        new[2,2][-1] = pack(1,[20,19,20,8])
        with self.assertRaisesRegex(ValueError,'岔路缺少 1'):
            verify(self.osm,params,new)

    def test_parallel_paths_to_same_destination(self):
        self.write({1:(3,5),2:(5,5),3:(7,4),4:(7,6),5:(9,5)},
                   [('footway',[1,2,3,5]),('footway',[2,4,5])])
        lines = [simplify(line,1) for kind,line in roads(self.osm)]
        self.assertIn([(5,-5),(7,-4)],lines)
        self.assertIn([(5,-5),(7,-6)],lines)
        self.assertNotIn([(5,-5),(9,-5)],lines)

    def test_distinct_ids_at_same_position(self):
        self.write({1:(10,20),2:(20,19),3:(30,20),4:(20,19),5:(20,8)},
                   [('primary',[1,2,3]),('path',[4,5])])
        lines = list(roads(self.osm))
        self.assertEqual([len(line) for _,line in lines],[3,2])
        self.assertEqual(audit(self.osm,(0,0,1,1),{(2,2):[]})['interior'],0)

    def test_same_way_revisits_junction(self):
        self.write({1:(1,5),2:(5,5),3:(7,5),4:(7,7),5:(5,8)},[('steps',[1,2,3,4,2,5])])
        ends = [p for _,line in roads(self.osm) for p in (line[0],line[-1])]
        self.assertEqual(ends.count((5,-5)),4)

    def test_shared_tile_edge(self):
        self.write({1:(60,10),2:(64,10),3:(68,10),4:(64,16)},
                   [('track',[1,2,3]),('path',[2,4])])
        params = (0,0,1,1)
        tiles = {(2,2):[pack(1,[60,10,64,10]),pack(2,[64,10,64,16])],
                 (3,2):[pack(1,[0,10,4,10]),pack(2,[0,10,0,16])]}
        self.assertEqual(verify(self.osm,params,tiles)['first_segments'],4)
        tiles[3,2].pop()
        with self.assertRaisesRegex(ValueError,'岔路缺少 1'):
            verify(self.osm,params,tiles)
        del tiles[3,2]
        self.assertEqual(verify(self.osm,params,tiles)['interior'],0)


def green_components(image):
    # 固定 260×260 原始截图，在同一块屏幕区域按八邻域检查山径连通性。
    points = {(x,y) for x in range(145,216) for y in range(75,145)
              if image.getpixel((x,y)) == (0,255,0)}
    groups = []
    while points:
        pending = [points.pop()]
        group = set(pending)
        while pending:
            x,y = pending.pop()
            for dx in (-1,0,1):
                for dy in (-1,0,1):
                    p = x+dx,y+dy
                    if p in points:
                        points.remove(p)
                        group.add(p)
                        pending.append(p)
        groups.append(group)
    return groups


class SimulatorJunctions(unittest.TestCase):
    def test_visible_forks_and_counterexample(self):
        from PIL import Image
        root = Path('docs/measurements/junctions')
        for scene, distance_squared in [('first2',8),('first4',26),('second4',25),
                                        ('third4',13),('intact',0)]:
            for version in ('old','new'):
                with self.subTest(scene=scene, version=version):
                    with Image.open(root/f'{version}-{scene}.png') as frame:
                        self.assertEqual(frame.size,(260,260))
                        rgb = frame.convert('RGB')
                    self.assertEqual(rgb.getpixel((130,130)),(255,0,0))
                    groups = green_components(rgb)
                    if version=='old' and distance_squared:
                        self.assertEqual(len(groups),2)
                        nearest = min((x-u)**2+(y-v)**2 for x,y in groups[0] for u,v in groups[1])
                        self.assertEqual(nearest,distance_squared)
                    else:
                        self.assertEqual(len(groups),1)
                        self.assertGreater(len(groups[0]),90)

    def test_two_real_routes(self):
        import json
        root = Path('docs/measurements/junctions')
        data = json.loads((root/'counts.json').read_text())
        for name in ('long','hk','auto'):
            before = data[name]['old']['checks']
            after = data[name]['new']['checks']
            self.assertEqual(before['first_segments'],after['first_segments'])
            self.assertGreater(before['missing_segments'],0)
            self.assertEqual(after['missing_segments'],0)
            self.assertGreater(after['joined'],before['joined'])
            self.assertEqual(after['eligible']-after['joined'],3 if name=='long' else 0)
        packages = json.loads((root/'packages.json').read_text())
        self.assertEqual(packages['new']['coverage']['junctions'],data['auto']['new']['checks'])
        self.assertEqual(packages['new']['inputs'],packages['old']['inputs'])
