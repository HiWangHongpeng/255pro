from unittest import TestCase

from tools.activity_fit import gap_context
from tools.lap_report import before_last, tail_parts, tail_detail
from tools.tail_trial import tail


def sample(last, losses=(), distance=3.25):
    windows = [(100000, 120000), (128000, 142000)]
    segments = [dict(start_s=(a-100000)/1000, end_s=(b-100000)/1000) for a,b in windows]
    return dict(timer_segments=segments, finish=dict(distance_after_fix_m=distance),
                gap_context=gap_context([], windows, [100000, 100000+last*1000], losses))


class FinishWindow(TestCase):
    def test_pause_and_loss_crossing_pause(self):
        fit = sample(14, [(3, 5), (11, 16), (18, 31), (35, 38)])
        self.assertEqual(tail_parts(fit), [
            ('loss',14,16), ('other',16,18), ('loss',18,20), ('pause',20,28),
            ('loss',28,31), ('other',31,35), ('loss',35,38), ('other',38,42)])
        html = tail_detail(fit)
        self.assertIn('计时 20 秒，其中已标失锁 10 秒。另有暂停 8 秒', html)
        self.assertIn('+3.25 米', html)

    def test_only_paused_losses(self):
        fit = sample(20, [(20, 28)], None)
        self.assertEqual(tail_parts(fit), [('pause',20,28), ('other',28,42)])
        self.assertIn('缺少里程', tail_detail(fit))

    def test_same_timestamp_and_threshold(self):
        fit = sample(42)
        self.assertEqual(tail_parts(fit), [])
        self.assertIn('同一秒', tail_detail(fit))
        self.assertNotIn('alert', tail_detail(sample(37)))
        self.assertIn('alert', tail_detail(sample(36)))
        self.assertEqual(tail_detail({}), '')

    def test_contradictory_times(self):
        fit = sample(19)
        fit['gap_context']['edges']['tail_timer_s'] += 8
        with self.assertRaisesRegex(ValueError, '不一致'):
            tail_parts(fit)

    def test_fit_time_and_point_index_are_independent(self):
        result = tail([[67,[66]], [74,[71]], [75,[71]]], 85, 35, 72)
        self.assertEqual((result['until_stop_s'],result['last_index']), (10,71))
        self.assertEqual(result['after_index_71'], [])
        result = tail([[67,[67]], [72,[72]], [83,[82]]], 84, 35, 92)
        self.assertEqual(result['after_index_71'], [72,82])
        self.assertEqual(result['until_stop_s'], 1)

    def test_bad_fixes(self):
        for bad in ([], [[67,[]]], [[67,[66,67]]], [[67,[72]]], [[21,[21]]],
                    [[85,[68]]], [[70,[70]], [68,[71]]], [[68,[68]], [70,[67]]]):
            with self.subTest(matches=bad), self.assertRaises(ValueError):
                tail(bad, 84, 35, 72)

    def test_two_time_axes_and_incomplete_groups(self):
        from tools.tail_report import series, render
        row = dict(tail=tail([[66,[65]], [68,[67]]], 84, 35, 72), indices=dict(lap=71),
                   fit=dict(position_gaps=[]))
        line = series('ended-map', row, 60, 85)
        self.assertIn('最后定位 68 秒 · 点序 67', line)
        self.assertIn('16 秒', line)
        self.assertIn('width:64.000%', line)
        self.assertIn('末圈点序 71', line)
        with self.assertRaises(ValueError):
            render(dict(runs={'ended-map':row}))

    def test_long_interval_before_same_second_stop(self):
        fit = sample(42)
        fit['position_gaps'] = [dict(start_s=17, end_s=42, timer_s=17, paused_s=8)]
        self.assertIn('同一秒', tail_detail(fit))
        self.assertIn('相隔 17 秒计时', before_last(fit))
        self.assertIn('扣除暂停 8 秒', before_last(fit))
        fit['gap_context']['edges']['first_s'] = 42
        self.assertEqual(before_last(fit), '')
        fit['gap_context']['edges']['last_s'] = 17
        self.assertEqual(before_last(fit), '')
