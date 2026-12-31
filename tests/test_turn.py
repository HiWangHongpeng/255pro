from unittest import TestCase

from tools.turn_trial import ARRIVAL, DEPART, TURN, SECONDS, index, screen_issues
from tools.turn_report import plot


class Turn(TestCase):
    def test_common_prefix_and_exact_reverse(self):
        stay = [index('stay',t) for t in range(SECONDS+8)]
        turn = [index('turn',t) for t in range(SECONDS+8)]
        self.assertEqual(stay[:DEPART+1],turn[:DEPART+1])
        self.assertEqual(stay[ARRIVAL:], [ARRIVAL]*(len(stay)-ARRIVAL))
        self.assertEqual(turn[DEPART:TURN+1],list(range(106,85,-1)))
        self.assertEqual(turn[TURN:SECONDS+1],list(reversed(turn[DEPART:TURN+1])))
        self.assertEqual(turn[SECONDS:], [ARRIVAL]*8)

    def test_near_must_clear_and_return(self):
        base = dict(flags=[dict(second=n,error_px=1.5) for n in range(75,SECONDS)],missing_red=[0])
        parked = dict(base,near=list(range(104,SECONDS)))
        self.assertFalse(screen_issues('stay-map',parked))
        self.assertTrue(screen_issues('turn-map',parked))
        early = list(range(104,117))
        self.assertTrue(screen_issues('turn-map',dict(base,near=early)))
        moved = dict(base,near=early+[149,150])
        self.assertFalse(screen_issues('turn-map',moved))
        self.assertTrue(screen_issues('stay-map',moved))
        self.assertTrue(screen_issues('turn-map',dict(moved,flags=moved['flags'][:-1])))
        self.assertTrue(screen_issues('turn-map',dict(moved,missing_red=[120])))

    def test_missing_samples_not_joined(self):
        self.assertIn('此段无计时内定位',plot('地图',[]))
        doc = plot('地图',[dict(at_s=109,from_end_m=1),dict(at_s=152,from_end_m=103)])
        self.assertEqual(doc.count('<circle '),2)
        self.assertNotIn('polyline',doc)
