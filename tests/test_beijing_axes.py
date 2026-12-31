"""独立重算北京连续回放的分圈时点、方向和共同位置差值。"""
from hashlib import sha256
import json
from pathlib import Path
from unittest import TestCase

from tools.beijing_axes import (SLOTS,SECONDS,chart,directions,forecast,pixel,playback,
                                point,route,sample_id)
from tools.beijing_mile import point as east,verify
from tools.distance_trial import cumulative,compare,paired


class SixDirections(TestCase):
    root=Path('docs/measurements/beijing')

    def test_points(self):
        self.assertEqual(len(set(pixel(i) for i in range(SECONDS+5))),SECONDS+5)
        for i in range(0,SECONDS+1,5):
            self.assertEqual(sample_id(point(i)[::-1]),i)
        self.assertIsNone(sample_id(None))
        with self.assertRaises(ValueError):
            sample_id((39,116))
        with self.assertRaises(ValueError):
            pixel(SECONDS+5)

    def test_predictions(self):
        self.assertEqual(forecast(cumulative(route())),dict(sphere_m=225,projected_m=225,equal_angle_m=193))
        self.assertEqual(forecast({'exact':[0,1609.34],'short':[0,1]}),
                         {'exact':1,'short':None})

    def test_east_measurements(self):
        original=json.loads((self.root/'mile/report.json').read_text())
        extra=json.loads((self.root/'axes-east.json').read_text())
        models=cumulative([east(i)[::-1] for i in range(SECONDS+5)])
        self.assertEqual(extra['predicted_input'],forecast(models))
        for slot in SLOTS:
            points=[(i,d) for (_,i),d in zip(original[slot]['fixes'],extra[slot]['cumulative_m'],strict=True)]
            self.assertEqual(extra[slot]['models'],compare(points,models))
            self.assertLess(extra[slot]['models']['max_abs_error_m']['equal_angle_m'],.02)

    def test_trial(self):
        data=json.loads((self.root/'axes/report.json').read_text())
        verify(data)
        self.assertEqual(data['gpx'],sha256(playback()).hexdigest())
        original=json.loads((self.root/'mile/report.json').read_text())
        self.assertEqual(data['programs'],original['programs'])
        models=cumulative(route())
        self.assertEqual(data['predicted_input'],forecast(models))
        series={}
        for slot in SLOTS:
            row=data[slot]
            points=[(i,d) for (_,i),d in zip(row['fixes'],row['cumulative_m'],strict=True)]
            series[slot]=points
            self.assertEqual(compare(points,models),row['models'])
            self.assertEqual(row['legs'],directions(points,models))
            self.assertEqual([tuple(s[:2]) for s in chart(row)['samples']],points)
            self.assertEqual(row['aligned']['pairs']+sum(row['aligned']['skipped'].values()),
                             row['decoded']['records']-1)
            if slot.startswith('auto-'):
                self.assertEqual(len(row['decoded']['actions']['distance']),1)
                # 保留预测差异。FIT 首圈终点看坐标，另行检查累计里程跨阈值的取样位置。
                crossing=next(i for i,d in points if d>=data['threshold_m'])
                self.assertEqual(row['lap_inputs'][0],crossing)
                self.assertEqual(crossing-data['predicted_input']['equal_angle_m'],1)
                self.assertEqual(crossing-data['predicted_input']['sphere_m'],-31)
                self.assertEqual(row['decoded']['actions']['distance'],[195.0])
        for mode in ('auto','manual'):
            self.assertEqual(paired(series[mode+'-map'],series[mode+'-control']),data[mode]['comparison'])
