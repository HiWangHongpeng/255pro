import gzip
import tempfile
import unittest
from pathlib import Path

import numpy as np
from prepare import bounds_for, fetch, mosaic, tile_id


class PreparationTests(unittest.TestCase):
    def test_bounds(self):
        west,south,east,north = bounds_for([(114.3,22.4),(114.32,22.45)],250)
        self.assertLess(west,114.297)
        self.assertGreater(east,114.323)
        self.assertLess(south,22.397)
        self.assertGreater(north,22.453)
        for end in [(180,0),(114,91),(float('nan'),22)]:
            with self.assertRaises(ValueError):
                bounds_for([(114.3,22.4),end],250)

    def test_offline_missing_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, '缓存'):
                fetch(Path(folder)/'tile', 'invalid', True)

    def test_four_tiles_around_origin(self):
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder)
            self.assertEqual(tile_id(-1,-1),'S01W001')
            for x in [-1,0]:
                for y in [-1,0]:
                    field = np.full((1201,1201), 10*y+x, dtype='>i2')
                    with gzip.open(cache/(tile_id(x,y)+'.hgt.gz'),'wb') as f:
                        f.write(field.tobytes())
            z,box,files = mosaic((-.125,-.125,.125,.125),cache,True)
            self.assertEqual(len(files),4)
            self.assertEqual(z.shape,(301,301))
            self.assertEqual(box,[-.125,-.125,.125,.125])
            self.assertEqual(z[0,0],-1)
            self.assertEqual(z[-1,-1],-10)
            self.assertTrue(np.all(z[151:,:151]==-11))

    def test_package_isolation(self):
        from contextlib import chdir
        import json
        from unittest.mock import patch
        from prepare import prepare
        import subprocess
        with tempfile.TemporaryDirectory() as folder, chdir(folder):
            route = Path('sample.gpx')
            route.write_text('<gpx><trk><trkseg><trkpt lon=".2" lat=".2"/><trkpt lon=".21" lat=".2"/></trkseg></trk></gpx>')
            def cached_osm(path, *args):
                path.write_text('<osm><node id="1" lon=".2" lat=".2"/><node id="2" lon=".21" lat=".2"/>'
                                '<way><nd ref="1"/><nd ref="2"/><tag k="highway" v="path"/></way></osm>')
            with patch('prepare.mosaic',return_value=(np.zeros((20,20)),[0,0,1,1],[])), patch('prepare.fetch',side_effect=cached_osm):
                first = prepare(route,250,True,False)
                report = json.loads((first/'report.json').read_text())
                self.assertAlmostEqual(report['distance_m'],1113.2,places=1)
                self.assertGreater(report['layers']['route'],0)
                self.assertFalse(report['programs'])
                self.assertTrue(report["elevation"]["low_relief"])
                self.assertEqual(report["elevation"]["climbs"],[])
                with patch('prepare.compile_programs',side_effect=subprocess.CalledProcessError(1,'make')):
                    with self.assertRaises(subprocess.CalledProcessError):
                        prepare(route,250,True,True)
                self.assertEqual(list(Path('build/packages').iterdir()),[])
                self.assertTrue((first/'preview.png').is_file())

    def test_capacity(self):
        from bundle import capacity
        programs = {'field.prg':{'bytes':768},'app.prg':{'bytes':256}}
        self.assertFalse(capacity(programs,None)['checked'])
        self.assertEqual(capacity(programs,1)['required_bytes'],1024)
        programs['app.prg']['bytes'] += 1
        with self.assertRaisesRegex(ValueError,'空间不足'):
            capacity(programs,1)

    def test_missing_road_node(self):
        from prepare import validate_osm
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'roads.osm'
            path.write_text('<osm><node id="1"/><way><nd ref="1"/><nd ref="2"/>'
                            '<tag k="highway" v="path"/></way></osm>')
            with self.assertRaisesRegex(ValueError,'缺少节点'):
                validate_osm(path)
            path.write_text('<osm><remark>timeout</remark></osm>')
            with self.assertRaisesRegex(ValueError,'不完整'):
                validate_osm(path)

    def test_incomplete_segments(self):
        from prepare import prepare
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'route.gpx'
            path.write_text('<gpx><trk><trkseg><trkpt lon="1" lat="2"/><trkpt lon="1" lat="3"/>'
                            '</trkseg><trkseg/></trk></gpx>')
            with self.assertRaisesRegex(ValueError,'断点'):
                prepare(path,250,True,False)

    def test_field_archive(self):
        from contextlib import chdir
        import json
        import zipfile
        from unittest.mock import patch
        from prepare import prepare
        from bundle import digest

        def osm(path,*args):
            path.write_text('<osm><node id="1" lon=".2" lat=".2"/><node id="2" lon=".21" lat=".2"/>'
                            '<way><nd ref="1"/><nd ref="2"/><tag k="highway" v="path"/></way></osm>')

        def compile_field(work,dest,target):
            self.assertEqual(target,'field')
            path = dest/'field.prg'
            path.write_bytes(b'x'*1025)
            return {path.name:dict(bytes=1025,sha256=digest(path))}

        with tempfile.TemporaryDirectory() as temp, chdir(temp):
            route = Path('路线 带空格.gpx')
            route.write_text('<gpx><rte><rtept lon=".2" lat=".2"/><rtept lon=".21" lat=".2"/></rte></gpx>')
            root = Path('输出 文件')
            with patch('prepare.mosaic',return_value=(np.zeros((20,20)),[0,0,1,1],[])), \
                 patch('prepare.fetch',side_effect=osm),patch('prepare.compile_programs',side_effect=compile_field):
                folder = prepare(route,250,True,True,'field',2,root)
                with zipfile.ZipFile(folder/'FR255-Pro.zip') as archive:
                    self.assertEqual(set(archive.namelist()),{'field.prg','说明.txt','report.json','preview.png'})
                    report = json.loads(archive.read('report.json'))
                    self.assertGreater(report['coverage']['probes'],0)
                    self.assertTrue(report['capacity']['checked'])
                with self.assertRaisesRegex(ValueError,'空间不足'):
                    prepare(route,250,True,True,'field',1,root)
                self.assertEqual(list(root.iterdir()),[folder])
                self.assertFalse(Path('build/tiles').exists())
                from bundle import verify_archive
                with zipfile.ZipFile(folder/'FR255-Pro.zip') as original, zipfile.ZipFile('damaged.zip','w') as changed:
                    for name in original.namelist():
                        changed.writestr(name,b'y'*1025 if name=='field.prg' else original.read(name))
                with self.assertRaisesRegex(ValueError,'程序校验'):
                    verify_archive('damaged.zip')
                from bundle import verify_copy
                original = folder/'FR255-Pro.zip'
                checked = verify_archive(original,route)
                self.assertEqual(checked['format_version'],2)
                from bundle import verify_map
                junctions = checked['coverage'].pop('junctions')
                verify_map(checked)  # 旧版没有路口检查表的包仍可读
                for field,value in [('joined',1),('missing_segments',1),('first_segments',-1)]:
                    checked['coverage']['junctions'] = {**junctions,field:value}
                    with self.assertRaisesRegex(ValueError,'岔路核查'):
                        verify_map(checked)
                checked['coverage']['junctions'] = junctions
                self.assertEqual(checked['coverage']['verified_tiles'],checked['tiles'])
                self.assertEqual(checked['coverage']['verified_segments'],checked['segments'])
                route.write_text(route.read_text()+'\n')
                with self.assertRaisesRegex(ValueError,'GPX'):
                    verify_archive(original,route)
                copy = Path('RENAMED.PRG')
                copy.write_bytes((folder/'field.prg').read_bytes())
                self.assertEqual(verify_copy(checked,copy),'field.prg')
                Path('app.prg').write_bytes(copy.read_bytes())
                with self.assertRaisesRegex(ValueError,'类型'):
                    verify_copy(checked,Path('app.prg'))
                copy.write_bytes(b'y'*1025)
                with self.assertRaisesRegex(ValueError,'不一致'):
                    verify_copy(checked,copy)
                with zipfile.ZipFile(original) as src:
                    for name in ('preview.png','说明.txt','report.json'):
                        with zipfile.ZipFile('mixed.zip','w') as mixed:
                            for item in src.namelist():
                                data = src.read(item)
                                if item==name:
                                    if name=='report.json':
                                        data = json.dumps({**checked,'tiles':checked['tiles']+1})
                                    else:
                                        data += b'changed'
                                mixed.writestr(item,data)
                        with self.subTest(item=name),self.assertRaisesRegex(ValueError,'不一致'):
                            verify_archive('mixed.zip')
