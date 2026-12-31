import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image,ImageDraw

from navigation import export_navigation
from tools.arrival_trial import flag_position, header, screen_issues
from tools.check_navigation import verify_navigation


class Arrival(TestCase):
    def test_repeated_endpoint_uses_projected_gpx_coordinates(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            tiles = root/'tiles'
            tiles.mkdir()
            (root/'generated').mkdir()
            code = root/'generated/Offline.mc'
            params = (-1,15,20000,27830)
            route = [(-1.001,15.002),(-1,15),(-1.002,15.001),(-1.002,15.001)]
            source,_,indices = export_navigation(tiles,params,route)
            code.write_text(source)
            self.assertIn('const END_X=-160; const END_Y=-111;',source)
            verify_navigation(root,params,route,len(indices))
            for error in ('END_X=160','END_U=-160','END_X=-161'):
                code.write_text(source.replace('END_X=-160',error))
                with self.assertRaisesRegex(ValueError,'终点'):
                    verify_navigation(root,params,route,len(indices))

    def test_flag_profiles(self):
        for x in (80,129,130,182):
            with self.subTest(x=x):
                image = Image.new('RGB',(260,260),'navy')
                draw = ImageDraw.Draw(image)
                y = 128
                left = x if x>=130 else x-12
                draw.rectangle([left-1,y-19,left+12,y-9],fill='black')
                draw.rectangle([x-1,y-18,x+1,y],fill='white')
                for row in range(3):
                    for col in range(row%2,4,2):
                        u,v = left+3*col,y-18+3*row
                        draw.rectangle([u,v,u+2,v+2],fill='white')
                draw.ellipse([125,125,135,135],fill='red')
                self.assertEqual(flag_position(image),(x,y))
                draw.point((left+5,y-13),fill='red')
                self.assertIsNone(flag_position(image))

    def test_flag_and_near_windows(self):
        good = dict(missing_red=[0,1],near=list(range(103,120)),
                    flags=[dict(second=s,error_px=2) for s in range(81,120)])
        self.assertFalse(screen_issues('end-map',good))
        self.assertTrue(screen_issues('out-map',good))
        self.assertFalse(screen_issues('out-map',dict(good,flags=[],near=[])))
        for bad in [dict(near=[1]+good['near']),dict(near=[115]),dict(flags=[]),
                    dict(missing_red=[77]),dict(flags=good['flags']+[dict(second=95,error_px=10)])]:
            self.assertTrue(screen_issues('end-map',{**good,**bad}))

    def test_replay_frames_and_recording_warnings(self):
        root = Path('docs/measurements/arrival')
        report = json.loads((root/'report.json').read_text())
        with Image.open(root/'near-reference.png') as template:
            near = header(template.convert('RGB'))
        for tag, index in [('out-map',4),('end-map',94),('end-map',112)]:
            screen = report['runs'][tag]['screen']
            self.assertFalse(screen_issues(tag,screen))
            flags = {p['second']:(p['x'],p['y']) for p in screen['flags']}
            with Image.open(root/f'{tag}-{index}.png') as image:
                self.assertEqual(flag_position(image),flags.get(index))
                self.assertEqual((header(image)==near).all(),index==112)
        for tag,run in report['runs'].items():
            self.assertTrue(run['fit']['crc'])
            self.assertFalse(run['operations']['missing'])
            self.assertEqual(report['memory'][tag]['unknown'],0)
            self.assertEqual(run['fit']['lap_positions']['matching_laps'],[1])
            self.assertEqual(run['fit']['over_5s'],int(tag!='out-map'))
            self.assertTrue(any(tag in issue for issue in report['issues']))
