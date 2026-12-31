import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

import numpy as np

from maps import tracks, export, compile_map
from navigation import compact, index_pages, plan, DensePage
from tools.dense_gpx import densify
from tools.check_navigation import verify_navigation, deviation


class DenseTests(unittest.TestCase):
    params = (0,0,27830,27830)

    def test_densify(self):
        source = np.array([[1,2,50],[1,2,50],[1,2.01,120],[1.005,2.02,500],[1,2,50]])
        dense = densify(source,36000)
        self.assertEqual(dense.shape,(36001,3))
        self.assertTrue(all((dense==p).all(axis=1).any() for p in source))
        with self.assertRaises(ValueError):
            densify(source,2)
        with self.assertRaises(ValueError):
            densify(source[:2],5)

    def test_reverse_and_crossing(self):
        points = [(i,0) for i in range(-250,251)]
        points += points[-2:249:-1]+[(0,i) for i in range(-1,-250,-1)]
        distances = list(range(len(points)))
        with self.assertRaises(DensePage):
            index_pages(points,distances,distances)
        route = [(x/111320,-y/111320) for x,y in points]
        grid,raw,ids = plan(self.params,route)
        self.assertLess(len(ids),len(route)//5)
        np.testing.assert_allclose(raw,distances,atol=1e-6)
        for i,(x,y) in enumerate(points):
            page = grid[(y//256)*10000+x//256]
            segments = [page[j:j+6] for j in range(0,len(page),6)]
            self.assertLessEqual(deviation(segments,x,y,i),1)
        self.assertIn(500,ids)
        self.assertIn(750,ids)

    def test_winding_route(self):
        # 不允许以直线弦长代替真实里程。回折中的同一位置必须能匹配两次。
        points = [(i*.5,1.7*math.sin(i/6)) for i in range(800)]
        points += points[-2::-1]
        d = [0]
        for a,b in zip(points,points[1:]):
            d.append(d[-1]+math.dist(a,b))
        ids = compact(points,d)
        self.assertLess(len(ids),len(points)//3)
        self.assertEqual([ids[0],ids[-1]],[0,len(points)-1])
        for i,j in zip(ids,ids[1:]):
            a,b = np.rint(points[i]),np.rint(points[j])
            for k in range(i,j+1):
                p = a+(b-a)*(d[k]-d[i])/(d[j]-d[i])
                self.assertLessEqual(math.dist(p,points[k]),1)

    def test_sparse_unchanged(self):
        route = [(0,0),(.0005,0),(.0007,0),(.001,0)]
        _,_,ids = plan(self.params,route)
        self.assertEqual(list(ids),list(range(4)))

    def test_corrupt_resource(self):
        path = Path('demo/route.gpx')
        dem = Path('build/demo.npz')
        params,tiles = compile_map(path,dem,'demo/roads.osm',20,4,1,250)
        route = next(tracks(path))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            ids = export(params,tiles,route,dem,root)
            result = verify_navigation(root,params,route,len(ids))
            self.assertEqual(result['checked_points'],len(route))
            nav = root/'tiles/navigation.xml'
            doc = ET.parse(nav)
            for node in doc.getroot():
                data = json.loads(node.text)
                for idx in range(4,len(data),6):
                    data[idx]+=10000
                node.text = json.dumps(data)
            doc.write(nav)
            with self.assertRaisesRegex(ValueError,'里程'):
                verify_navigation(root,params,route,len(ids))
            nav.write_text('<jsonDataResources/>')
            with self.assertRaisesRegex(ValueError,'缺失'):
                verify_navigation(root,params,route,len(ids))

    def test_reject_mixed_points_before_download(self):
        from prepare import prepare
        from unittest.mock import patch
        with TemporaryDirectory() as folder, patch('prepare.mosaic') as download:
            path = Path(folder)/'route.gpx'
            for extra in ['<rtept lat="1" lon="2"/>','<extensions><trkpt lat="1" lon="2"/></extensions>']:
                path.write_text('<gpx><trk><trkseg><trkpt lat="1" lon="1"/>'+extra+
                                '<trkpt lat="1" lon="1.01"/></trkseg></trk></gpx>')
                with self.assertRaisesRegex(ValueError,'混用'):
                    prepare(path,250,False,False)
            download.assert_not_called()

    def test_wrong_progress_at_intersection(self):
        page = [[0,-10,0,20,500,20]]
        self.assertEqual(deviation(page,0,0,510),0)
        self.assertEqual(deviation(page,0,0,20),math.inf)
        self.assertEqual(deviation(page,0,-10,499.5),0)

    def test_report(self):
        from bundle import verify_map
        folder = Path(__file__).resolve().parents[1]/'docs/measurements'
        data = json.loads((folder/'dense-package.json').read_text())
        verify_map(data)
        self.assertEqual(data['navigation']['checked_points'],36001)
        for field,bad in [('pages',0),('max_page_segments',129),('checked_points',215),
                          ('retained_points',36002),('max_error_m',1.01)]:
            with self.assertRaisesRegex(ValueError,'导航页'):
                verify_map({**data,'navigation':{**data['navigation'],field:bad}})
