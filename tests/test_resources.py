import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from maps import pack,raster
from tools.check_corridor import verify_resources


class ResourceChecks(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.build = Path(temp.name)
        self.tiles = self.build/'tiles'
        self.tiles.mkdir()
        self.rows = [('0','tile0','b0'),('1','tile1','b1')]
        self.data = {(0,0):[pack(3,[20,12,64,12])],(1,0):[pack(3,[0,12,14,12])]}
        self.bitmaps = self.tiles/'bitmaps.xml'
        self.bitmaps.write_text('<drawables><bitmap id="b0" filename="b0.png"/>'
                                '<bitmap id="b1" filename="b1.png"/></drawables>')
        self.xml = self.tiles/'tiles.xml'
        self.xml.write_text('<jsonDataResources>'+''.join(
            f'<jsonData id="tile{i}">{json.dumps(words)}</jsonData>'
            for i,words in enumerate(self.data.values()))+'</jsonDataResources>')
        for x,y in self.data:
            raster(self.data,x,y).save(self.tiles/f'b{x}.png')

    def test_neighbor_edges(self):
        self.assertEqual(verify_resources(self.build,self.rows),self.data)
        image = raster(self.data,0,0)
        image.putpixel((0,0),(255,255,255))
        image.save(self.tiles/'b0.png')
        with self.assertRaisesRegex(ValueError,'重绘'):
            verify_resources(self.build,self.rows)

    def test_invalid_vector(self):
        template = self.xml.read_text()
        for word in [-1,1<<30,pack(2,[1,0,65,1]),True,0.5]:
            self.xml.write_text(template.replace(str(self.data[0,0]),json.dumps([word])))
            with self.subTest(word=word),self.assertRaisesRegex(ValueError,'编码越界'):
                verify_resources(self.build,self.rows)
        self.xml.write_text(template.replace('tile1','tile0'))
        with self.assertRaisesRegex(ValueError,'重复'):
            verify_resources(self.build,self.rows)

    def test_mismatched_resources(self):
        with self.assertRaisesRegex(ValueError,'重复'):
            verify_resources(self.build,[self.rows[0],self.rows[0]])
        with self.assertRaisesRegex(ValueError,'重绘'):
            verify_resources(self.build,[('0','tile0','b1'),('1','tile1','b0')])
        self.bitmaps.write_text(self.bitmaps.read_text().replace('b1.png','b0.png'))
        with self.assertRaisesRegex(ValueError,'文件名'):
            verify_resources(self.build,self.rows)
