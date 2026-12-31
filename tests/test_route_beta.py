from importlib.util import find_spec
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

from bundle import verify_archive,PROJECT
from tools import beijing_route as bj,route_beta as beta
from tools.beijing_route_trial import verify
from tools.route_viewer import page


class TestRouteSource(unittest.TestCase):
    def test_section(self):
        pair=[('w',1,''),('w',2,'route')]
        self.assertEqual(bj.section([('n',1,'')]+pair,1,2,2),[1,2])
        for bad in ([],pair+pair,pair[:1]+[('w',2,'alternate')],pair[:1]+[('n',2,'')]):
            with self.assertRaises(ValueError):
                bj.section(bad,1,2,2)

    def test_direction(self):
        a,b,c=(1,0,0),(2,1,0),(3,1,1)
        self.assertEqual(bj.join([5,6],{5:[b,a],6:[b,c]},1,3),[a,b,c])
        for ways in ({5:[a,b]}, {5:[a,b],6:[(4,1,0),c]}, {5:[a,a],6:[a,c]},
                     {5:[a,b],6:[b,a]}):
            with self.assertRaises(ValueError):
                bj.join([5,6],ways,1,3)

    def test_offline_cache(self):
        with patch.object(bj,'PBF',Path('missing-cache.pbf')):
            with self.assertRaisesRegex(ValueError,'缓存'):
                bj.extract((0,0,1,1),None,True)

    @unittest.skipUnless(find_spec('shapely') and find_spec('osmium'),'北京制图依赖可选')
    def test_crossing(self):
        with tempfile.TemporaryDirectory() as tmp:
            poly,raw,out=(Path(tmp,name) for name in ('test.poly','raw.osm','extract.osm'))
            poly.write_text('test\n1\n0 0\n1 0\n1 1\n0 1\n0 0\nEND\nEND\n')
            raw.write_text('<osm version="0.6"><node id="1" lat="0.5" lon="0.1"/>'
                           '<node id="2" lat="0.5" lon="0.9"/><way id="3"><nd ref="1"/>'
                           '<nd ref="2"/><tag k="highway" v="path"/></way></osm>')
            with patch.object(bj,'PBF',raw),patch.object(bj,'POLYGON',poly):
                hashes=bj.extract((.4,.4,.6,.6),out,True)
                self.assertEqual(set(hashes),{poly.name,raw.name})
                xml=ET.parse(out)
                self.assertEqual([x.get('ref') for x in xml.findall('way/nd')],['1','2'])
                self.assertEqual([x.get('id') for x in xml.findall('node')],['1','2'])
                with self.assertRaisesRegex(ValueError,'边界'):
                    bj.extract((.4,.4,1.1,.6),out,True)
                poly.write_text(poly.read_text().replace('0 0\nEND','0 1\nEND'))
                with self.assertRaisesRegex(ValueError,'闭合'):
                    bj.validate_area((.4,.4,.6,.6),poly)


class TestRouteBeta(unittest.TestCase):
    def setUp(self):
        self.app_id='a'*32
        self.filename=beta.PART+'/test.prg'
        self.manifest=(f'<manifest><application type="datafield" entry="FieldApp" id="{self.app_id}">'
                       f'<product partNumber="{beta.PART}" filename="{self.filename}" '
                       'minFirmwareVersion="2502" sig="ok"/></application></manifest>').encode()
        self.files={'manifest.xml':self.manifest,'manifest.sig2':b's','dev_key.pub':b'p',self.filename:b'prg'}

    def test_config(self):
        base=PROJECT/'field.xml'
        normal=ET.parse(base).find('{*}application').get('id')
        with patch.dict(os.environ,CIQ_BETA_ID='',CIQ_KEY=str(base)):
            for key in ('',normal,self.app_id):
                os.environ['CIQ_BETA_ID']=key
                with self.assertRaises(ValueError):
                    beta.config()
            with tempfile.NamedTemporaryFile() as temp:
                os.environ['CIQ_KEY']=temp.name
                self.assertEqual(beta.config(),(self.app_id,Path(temp.name).resolve()))

    def test_iq(self):
        prg,info=beta.unpack(self.files,self.app_id)
        self.assertEqual(prg,b'prg')
        self.assertEqual(info['min_firmware'],'2502')
        for key in ('dev_key.pub','manifest.sig2',self.filename):
            with self.assertRaises(ValueError):
                beta.unpack({**self.files,key:b''},self.app_id)
        with self.assertRaises(ValueError):
            beta.unpack({**self.files,'extra.prg':b'other'},self.app_id)

    def test_wrong_manifest(self):
        for marker in (b'datafield',b'FieldApp',self.app_id.encode(),beta.PART.encode(),b'2502'):
            with self.assertRaises(ValueError):
                beta.unpack({**self.files,'manifest.xml':self.manifest.replace(marker,b'other')},self.app_id)

    def test_archive(self):
        report=dict(programs={'field.prg':{}},beta=dict(filename=beta.IQ,part=beta.PART,bytes=4,sha256='0'*64))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp,'sample.zip')
            with zipfile.ZipFile(path,'w') as z:
                z.writestr('report.json',json.dumps(report))
                z.writestr(beta.IQ,b'test')
            with self.assertRaisesRegex(ValueError,'IQ'):
                verify_archive(path)

    def test_viewer_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp,'index.html')
            page([dict(name='</script><b>')],path,'<b>署名</b>')
            self.assertIn('&lt;b&gt;署名',path.read_text())
            self.assertIn(r'\u003c/script>\u003cb>',path.read_text())
            self.assertNotIn('</script><b>',path.read_text())

    def test_simulation(self):
        for route in ('ring','xishan','hk'):
            root=PROJECT/'docs/measurements/beijing/routes'/route
            result=json.loads((root/'report.json').read_text())
            package=json.loads((root/'package.json').read_text())
            verify(result)
            self.assertEqual(result['prg'],package['programs']['field.prg']['sha256'])
            self.assertEqual(result['iq'],package['beta']['sha256'])
            self.assertEqual(result['gpx'],package['gpx'])
            self.assertEqual(result['memory']['samples'],result['frames'])
            self.assertLess(result['memory']['max_displayed_kB'],205)
            self.assertLess(result['states']['off'][0]['last'],result['states']['back'][0]['first'])
            with self.assertRaises(ValueError):
                verify({**result,'missing_red':[250]})
