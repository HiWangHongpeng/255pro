from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np
from PIL import Image, ImageDraw

from tools.ahead_trial import compare, expected, frame_mode, pixels
from tools.check_navigation import read_pages


class AheadChecks(TestCase):
    def test_unsorted_or_overlapping_pages(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'generated').mkdir()
            (root/'tiles').mkdir()
            (root/'generated/Offline.mc').write_text('if (key==0) { return Rez.JsonData.nav0; }')
            xml = root/'tiles/navigation.xml'
            for start in (0,10,29,30,170):
                xml.write_text('<jsonDataResources><jsonData id="nav0">'
                               f'[0,0,20,0,10,20,20,0,10,0,{start},10]'
                               '</jsonData></jsonDataResources>')
                if start<30:
                    with self.assertRaisesRegex(ValueError,'重叠或倒序'):
                        read_pages(root)
                else:
                    self.assertEqual(read_pages(root)[0][1][4],start)

    def test_report_refuses_incomplete_sequence(self):
        from tools.ahead_report import render
        with self.assertRaisesRegex(ValueError,'不完整'):
            render(Path('unused'),dict(field=dict(frames=[dict(second=1)])))

    def test_pixels_exclude_other_labels(self):
        image = Image.new('RGB',(260,260))
        draw = ImageDraw.Draw(image)
        draw.line((130,161,130,185),fill='yellow')
        draw.point((114,130),fill=(255,170,85))
        self.assertEqual(len(pixels(image)),0)
        draw.line([(142,126),(148,130),(142,134)],fill='yellow',width=3)
        ink = pixels(image)
        result = compare(ink,np.array([15,0]),np.array([1,0]))
        self.assertLess(result['error_px'],1)
        self.assertTrue(result['front_narrower'])
        self.assertFalse(compare(ink,np.array([15,0]),np.array([-1,0]))['front_narrower'])
        with self.assertRaises(ValueError):
            pixels(image.resize((130,130)))

    def test_reference_all_zoom_levels(self):
        # 独立参考中的米制 y 向南增加，与屏幕方向一致。
        for direction in np.array([[0,1],[0,-1],[1,0],[-1,0]]):
            d = np.array([0,10000])
            xy = np.outer(d,direction)
            for z in (1,2,4):
                offset,unit = expected(xy,d,21,z)
                np.testing.assert_allclose(offset,direction*15)
                np.testing.assert_allclose(unit,direction)

    def test_mode_windows(self):
        self.assertEqual([frame_mode('app',n) for n in (7,18,30,44,50,61,81)],
                         ['1x','2x','4x','pan','pan','4x','end'])
        self.assertEqual([frame_mode('field',n) for n in (21,26,31,35,41,81)],
                         ['1x','transition','pause','transition','1x','end'])
