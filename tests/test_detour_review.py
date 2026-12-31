import unittest
from tools.detour_review import review


def trial(**changes):
    row = dict(run_id='a',kind='detour',start_s='0',alert_s='15',return_s='40',
               clear_s='50',end_s='60',new_alerts='1')
    return {**row, **changes}


class DetourReviewTests(unittest.TestCase):
    def setUp(self):
        self.rows = [trial(run_id=str(i)) for i in range(10)]
        self.rows += [trial(kind='normal',alert_s='',return_s='',clear_s='',end_s='36000'),
                      trial(kind='lost',alert_s='',return_s='',clear_s='',new_alerts='0',
                            start_s='36000',end_s='36010')]

    def test_limits(self):
        self.rows[0].update(alert_s='20',clear_s='55')
        self.assertEqual(review(self.rows)['issues'],[])
        self.rows[1].update(alert_s='',clear_s='',new_alerts='0')
        result = review(self.rows)
        self.assertEqual(result['timely'],9)
        self.assertEqual(result['issues'],['第 3 行漏报'])

    def test_timing(self):
        for alert,clear in [('14.9','49'),('21','56'),('22','')]:
            result = review([trial(alert_s=alert,clear_s=clear)])
            self.assertEqual(result['timely'],0)
            self.assertIn('解除',result['issues'][1])

    def test_control(self):
        self.rows[-2]['new_alerts']='2'
        self.rows[-1]['new_alerts']='1'
        self.assertEqual(len(review(self.rows)['issues']),2)
        self.rows[-2]['end_s']='35999'
        self.assertEqual(review(self.rows)['long_windows'],0)

    def test_invalid(self):
        for rows in ([trial(),trial()], [trial(return_s='19')], [trial(end_s='nan')],
                     [trial(clear_s='61')], [trial(new_alerts='0')], [trial(alert_s='')]):
            with self.assertRaises(ValueError):
                review(rows)
