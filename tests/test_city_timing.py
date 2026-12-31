import unittest

from tools.city_timing import clock,observation,percentile,samples


class Timing(unittest.TestCase):
    def test_same_position(self):
        keys=[(i,0) for i in range(10)]
        data=clock('FIX,25,28,4,0\nDRAW,30,61,4,0\nFIX,71,80,4,0\nDRAW,82,101,4,0',keys)
        self.assertEqual(data['first_render_p95_ms'],36)
        self.assertEqual(data['max_render_cost_ms'],31)
        self.assertEqual(data['callbacks'],2)
        self.assertEqual(data['unique'],1)
        self.assertEqual(data['repeated'],1)
        self.assertEqual(data['missing_draw'],[])

    def test_replaced(self):
        data=clock('FIX,0,1,4,0\nFIX,2,3,5,0\nDRAW,3,4,5,0',[(i,0) for i in range(8)])
        self.assertEqual(data['missing_draw'],[4])
        self.assertEqual(data['missing_fix'],list(range(6,198)))
        self.assertEqual(data['undrawn_callbacks'],1)
        self.assertIsNone(data['first_render_p95_ms'])

    def test_bad_clock(self):
        keys=[(i,0) for i in range(10)]
        for msg in ['FIX,9,8,4,0','DRAW,10,15,6,0','FIX,25,30,10,0',
                    'FIX,11,12,4','Internal error','DRAW,4,6,4,0']:
            with self.assertRaises(ValueError):
                clock('FIX,1,7,4,0\n'+msg+'\nDRAW,35,38,4,0',keys)
        with self.assertRaises(ValueError):
            clock('FIX,1,7,4,0\nDRAW,8,12,4,0',keys+[keys[4]])

    def test_nearest_rank(self):
        self.assertEqual(percentile(list(range(185)),194),184)
        self.assertIsNone(percentile(list(range(184)),194))

    def test_times(self):
        times=[[125+i*50,126+i*50,i//20] for i in range(4000)]
        stamps=[126+i*250 for i in range(800)]
        self.assertEqual(samples(times,100,stamps)[2],[125,126,0])
        for item in [[400,401,0],[300,299,0],[275,276,2],[275,276,-1]]:
            broken=times.copy()
            broken[3]=item
            with self.assertRaises(ValueError):
                samples(broken,100,stamps)
        with self.assertRaises(ValueError):
            samples(times,99,stamps)
        with self.assertRaises(ValueError):
            samples(times[:-1],100,stamps)

    def test_short_appearance(self):
        shots=[[[i],1,True] for i in range(200)]
        data=[[i*50,i*50+5,i//20] for i in range(4000)]
        for i in range(200,239):
            data[i][2]=9
        view=observation(data,shots,list(range(206)),[10,11,12])
        self.assertEqual(view['hz20']['missing'],[10])
        self.assertEqual(view['only_hz20'],[11])
        self.assertEqual(view['phase_missing'],[[10,11]]*4+[[10]])
        self.assertEqual(view['missing_windows'],[[10,9,11,55]])
        self.assertEqual(view['prior_recovered'],[11,12])

    def test_replay(self):
        from bundle import digest
        from maps import tracks
        from tools.city_timing import BASELINE,Grid,read,simulated_pixel,verify
        from tools.city_timing_page import panels
        folder=BASELINE.parent/'timing'
        first=read(BASELINE/'report.json')
        r=read(folder/'report.json')
        verify(r)
        self.assertEqual(r['playback'],digest(folder/'map.gpx'))
        self.assertEqual(r['playback'],first['map']['playback'])
        self.assertEqual(r['map']['prg'],first['map']['prg'])
        self.assertEqual(r['control']['prg'],first['control']['prg'])
        grid=Grid(4)
        keys=[simulated_pixel(grid,*p) for p in next(tracks(folder/'map.gpx'))]
        trail=clock((folder/'trace.txt').read_text(),keys)
        self.assertEqual(trail,r['trace']['clock'])
        self.assertEqual(trail['undrawn_callbacks'],0)
        self.assertEqual(trail['first_render_p95_ms'],69)
        samples_by_group=read(folder/'samples.json')
        for name in ('map','trace'):
            item=read(folder/(name+'-frames.json'))
            view=r[name]['view']
            rebuilt=observation(item['times'],item['shots'],keys,r['historical'])
            for k,v in rebuilt.items():
                self.assertEqual(v,view[k])
            self.assertEqual(view['phase_missing'],[view['hz20']['missing']]*5)
            self.assertEqual(view['prior_recovered'],r['historical'])
            active=samples_by_group['series'][name]
            self.assertEqual([t for t,_ in active],[t for _,t,_ in item['times'][2::5]])
            self.assertEqual(max(samples_by_group['used_kB'][i] for _,i in active),
                             r[name]['memory']['max_displayed_kB'])
        self.assertEqual(r['map']['view']['hz20']['matched'],194)
        self.assertEqual(r['map']['view']['hz20']['p95_ms'],983)
        self.assertEqual(r['trace']['view']['hz20']['missing'],trail['missing_fix'])
        self.assertEqual(r['trace']['view']['missing_but_in_fit'],[164,169,171])
        data,targets=panels(r,first['map']['screen']['delay'])
        self.assertEqual(len(targets),19)
        self.assertIn(164,data['trace']['fit'])
        self.assertNotIn(164,data['trace']['fix'])
