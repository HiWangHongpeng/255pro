import tempfile
from pathlib import Path
from unittest import TestCase

from tools.ahead_trial import read_schedule
from tools.meter_trial import PLAN, SECONDS, expected_events
from tools.ram_check import analyze, read


WINDOWS = [dict(start_s=0,end_s=27),dict(start_s=35,end_s=115),dict(start_s=125,end_s=144)]


def reading(at,used,n):
    return dict(at_s=str(at),used_bytes=str(used),samples=str(n))


class RamReadings(TestCase):
    def test_bytes_limit_and_time_tolerance(self):
        report = analyze([reading(25,120000,52),reading(127,209920,248)],WINDOWS)
        self.assertEqual(report['issues'],[])
        self.assertEqual([x['pause'] for x in report['readings']],[1,2])
        self.assertEqual(report['max_observed_bytes'],205*1024)
        self.assertIn('超过',analyze([reading(28,209921,52)],WINDOWS)['issues'][0])

    def test_missing_and_reload(self):
        rows = [reading(28,203000,65),reading(30,203000,65),
                reading(114,'--',70),reading(119,100000,2)]
        report = analyze(rows,WINDOWS)
        self.assertEqual(len(report['issues']),4)
        self.assertEqual(report['max_observed_bytes'],203000)
        missing = analyze([reading(30,'--',0)],WINDOWS)
        self.assertIsNone(missing['max_observed_bytes'])
        self.assertTrue(missing['issues'])

    def test_unmatched_and_ambiguous(self):
        row = reading(41,100000,8)
        for windows in [WINDOWS,[dict(start_s=0,end_s=144)],
                        [dict(start_s=0,end_s=35),dict(start_s=40,end_s=42),dict(start_s=43,end_s=46)]]:
            report = analyze([row],windows)
            self.assertIsNone(report['readings'][0]['pause'])
            self.assertEqual(len(report['issues']),1)

    def test_invalid_rows(self):
        for bad in [[],[reading('nan',1,2)],[reading(30,0,1)], [reading(30,'1.5',2)],
                    [reading(30,'--',-1)], [reading(30,120000,0)],
                    [reading(31,1,2),reading(29,2,3)], [dict()]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                analyze(bad,WINDOWS)

    def test_csv_header(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'test.ram.csv'
            path.write_text('at_s,used_bytes,samples\n30,129000,62\n',encoding='utf-8-sig')
            self.assertFalse(read(path,dict(timer_segments=WINDOWS))['issues'])
            path.write_text('at_s,used_kb,samples\n30,129,62\n')
            with self.assertRaises(ValueError):
                read(path,dict(timer_segments=WINDOWS))

    def test_schedule_matches_two_pauses(self):
        commands = [(v,k) for k,v in PLAN.items()]+[(125+250*i,'sample') for i in range(SECONDS*4)]
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'test.ui'
            path.write_text('\n'.join(f'{name} {t+1000}' for t,name in sorted(commands)))
            _,actions,times = read_schedule(path,'field',plan=PLAN,seconds=SECONDS)
            self.assertEqual(len(times),576)
            self.assertEqual([r['kind'] for r in expected_events(actions)],
                             ['manual','pause','resume','pause','resume','stop'])
            with self.assertRaises(ValueError):
                read_schedule(path,'field')

    def test_label_on_original_capture(self):
        from PIL import Image
        from tools.meter_trial import ram_label
        for file, expected in [('ram/calibration.png',True), ('ahead/field-31.png',False),
                               ('ahead/field-21.png',False)]:
            with Image.open(Path('docs/measurements')/file) as im:
                self.assertEqual(ram_label(im), expected)
        with self.assertRaises(ValueError):
            ram_label(Image.new('RGB',(130,130)))

    def test_swapped_and_missing_screens(self):
        from tools.meter_trial import TAGS, WINDOWS, screen_issues
        runs = {}
        for k in TAGS:
            windows = {}
            for phase, seconds in WINDOWS.items():
                labels = len(seconds) if phase!='running' and k=='meter-map' else 0
                windows[phase] = dict(frames=len(seconds),center_red=len(seconds),
                                      ram_label=labels,arrow=0)
            runs[k] = dict(windows=windows)
        memory = {k:dict(unknown=0) for k in TAGS}
        self.assertEqual(screen_issues(runs,memory),[])
        self.assertEqual(len(screen_issues(dict(zip(TAGS,reversed(list(runs.values())))),memory)),4)
        runs['meter-map']['windows']['second']['arrow'] = 1
        runs['meter-map']['windows']['running']['center_red'] = 0
        memory['meter-control']['unknown'] = 2
        self.assertEqual(len(screen_issues(runs,memory)),3)

    def test_short_report_with_and_without_samples(self):
        from tools.gap_report import ram_section
        row = {'fit':{}}
        self.assertEqual(ram_section({'base':row}), '')
        row['fit']['field_memory'] = analyze([reading(30,209921,71),reading(120,'--',140)],WINDOWS)
        html = ram_section({'<test>':row})
        self.assertIn('209,921 B',html)
        self.assertIn('超过 205 KiB',html)
        self.assertIn('暂停 2 · RAM -- · N 140',html)
        self.assertIn('&lt;test&gt;',html)

    def test_clock_flags_survive_paired_events(self):
        from tools.meter_trial import TAGS, clock_issues
        runs = {tag:dict(clocks=dict(outside_tolerance=[],summary_minus_observed={})) for tag in TAGS}
        self.assertEqual(clock_issues(runs),[])
        runs[TAGS[0]]['clocks'] = dict(outside_tolerance=['timer_s'],
                                       summary_minus_observed=dict(timer_s=2.029))
        runs[TAGS[1]]['clocks'] = dict(outside_tolerance=['paused_s'],
                                       summary_minus_observed=dict(paused_s=-2.01))
        a,b = clock_issues(runs)
        self.assertIn('+2.029',a)
        self.assertIn('-2.010',b)
