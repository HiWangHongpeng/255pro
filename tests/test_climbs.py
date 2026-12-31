import unittest
import numpy as np
from climbs import analyze, resample


class ClimbTests(unittest.TestCase):
    def test_linear_ascent(self):
        x = np.arange(0,1001,25)
        h,up,grade,hills = analyze(x,x*.10)
        self.assertAlmostEqual(up[0],100)
        self.assertAlmostEqual(up[-1],0)
        self.assertAlmostEqual(up[20],50)
        self.assertAlmostEqual(grade[20],10)
        self.assertEqual(hills,[[0,1000,0,10,2]])

    def test_descent(self):
        x = np.arange(0,1001,25)
        _,up,grade,hills = analyze(x,100-x*.1)
        self.assertFalse(up.any())
        self.assertAlmostEqual(grade[20],-10)
        self.assertEqual(hills,[])

    def test_distinct_hills(self):
        x = np.arange(0,3001,25)
        _,up,_,hills = analyze(x,np.interp(x,[0,1000,2000,3000],[0,100,50,250]))
        self.assertEqual(len(hills),2)
        self.assertGreater(hills[0][2],180)
        self.assertEqual(hills[1][2],0)
        self.assertTrue((np.diff(up)<=0).all())

    def test_short_route(self):
        x,lon,lat = resample([(0,0),(1,1)],[0,4])
        self.assertEqual(x.tolist(),[0,4])
        self.assertEqual(analyze(x,np.array([2,3]))[3],[])

    def test_bad_elevation(self):
        for err in (np.nan,np.inf,-32768):
            with self.assertRaises(ValueError):
                analyze(np.array([0,20]),np.array([1,err]))

    def test_sampling_edges(self):
        from pathlib import Path
        import tempfile
        from climbs import heights
        with tempfile.TemporaryDirectory() as tmp:
            dem = Path(tmp)/'dem.npz'
            np.savez(dem,z=np.array([[10,20],[30,40]]),bounds=[0,0,1,1])
            np.testing.assert_allclose(heights(dem,np.array([0,.5,1]),np.array([1,.5,0])),[10,25,40])
            with self.assertRaises(ValueError):
                heights(dem,np.array([-1]),np.array([0]))

    def test_watch_quarters(self):
        from climbs import checkpoints
        self.assertEqual(checkpoints([100500,90500,80500,70500,60500,50500,500]),[100,80,70,50])

    def test_reference(self):
        from tools.check_ascent import evaluate
        report = dict(gpx='a'*64,elevation=dict(low_relief=False,quarter_remaining_m=[550,230,120,30]))
        row = dict(gpx_sha256='a'*64,reference='fixture',remaining_0_m=500,remaining_25_m=200,
                   remaining_50_m=100,remaining_75_m=0)
        self.assertTrue(evaluate([report],[row])[0]['within_all'])
        self.assertFalse(evaluate([report],[dict(row,remaining_0_m=499)])[0]['within_all'])
        for bad in (dict(row,remaining_0_m='nan'),dict(row,remaining_0_m=100),
                    dict(row,gpx_sha256='b'*64),dict(row,reference='')):
            with self.assertRaises(ValueError):
                evaluate([report],[bad])
        with self.assertRaises(ValueError):
            evaluate([report,report],[row,row])

    def test_noisy_flat_route(self):
        x = np.arange(0,10001,25)
        z = np.random.default_rng(42).normal(0,1,len(x))
        stats = {}
        h,up,_,hills = analyze(x,z,diagnostics=stats)
        self.assertTrue(stats['low_relief'])
        self.assertEqual(stats['filter_points'],11)
        self.assertLess(up[0],stats['baseline_ascent_m']/2)
        self.assertLess(up[0],30)
        self.assertEqual(hills,[])
        self.assertTrue((np.diff(up)<=0).all())
        self.assertEqual(up[-1],0)
        np.testing.assert_array_equal(h[[0,-1]],z[[0,-1]])

    def test_gentle_rolling_route(self):
        x = np.arange(0,10001,25)
        for wave in (500,1000,2000):
            z = 10*np.sin(2*np.pi*x/wave)
            stats = {}
            _,up,_,_ = analyze(x,z,diagnostics=stats)
            self.assertTrue(stats['low_relief'])
            self.assertEqual(stats['filter_points'],5)
            expected = 20*10000/wave
            self.assertLess(abs(up[0]-expected),expected*.1)

    def test_filter_boundaries(self):
        for length,rise in [(975,0),(1000,30),(2000,100)]:
            x = np.arange(0,length+1,25)
            z = x*rise/length + 5*(-1.)**np.arange(len(x))
            z[0],z[-1] = 0,rise
            stats = {}
            h,_,_,_ = analyze(x,z,diagnostics=stats)
            self.assertEqual(stats['filter_points'],5)
            self.assertEqual(stats['low_relief'],rise<30)
            old = np.convolve(np.pad(z,2,mode='edge'),np.array([1,2,3,2,1])/9,'valid')
            np.testing.assert_array_equal(h[1:-1],old[1:-1])

    def test_symmetric_filter(self):
        x = np.arange(0,10001,25)
        z = 10*np.sin(2*np.pi*x/2000)+np.random.default_rng(42).normal(0,2,len(x))
        h,up,_,_ = analyze(x,z)
        reverse,down,_,_ = analyze(x,z[::-1])
        np.testing.assert_allclose(h,reverse[::-1])
        self.assertAlmostEqual(up[0]-down[0],z[-1]-z[0])
        self.assertLess(abs(up[0]-100),30)

    def test_noisy_repeated_hills(self):
        from tools.relief_benchmark import trials
        for wave in (500,1000):
            result = trials(wave,2)
            self.assertEqual(result['wide'],0)
            self.assertEqual(result['within'],[100,100])

    def test_unsigned_descent(self):
        stats = {}
        x = np.arange(0,1001,25)
        analyze(x,np.arange(len(x),0,-1,dtype=np.uint16),diagnostics=stats)
        self.assertEqual(stats['raw_ascent_m'],0)

    def test_dense_slopes(self):
        from tools.relief_benchmark import trials
        for noise in (1,2):
            result = trials(250,noise)
            self.assertEqual(result['within'],[0,100])
            self.assertLess(result['mae_m'][1],15)

    def test_short_slope_symmetry(self):
        x = np.arange(0,10001,25)
        for start,mode in [(0,'short_slopes'),(200,'mixed_slopes')]:
            z = 10*np.sin(2*np.pi*x/250)
            z[:start] = 0
            z += np.random.default_rng(89).normal(0,1,len(z))
            info = {}
            h,up,_,_ = analyze(x,z,diagnostics=info)
            self.assertEqual(info['filter_mode'],mode)
            self.assertTrue(info['low_relief'])
            self.assertTrue((np.diff(up)<=0).all())
            self.assertEqual(up[-1],0)
            np.testing.assert_array_equal(h[[0,-1]],z[[0,-1]])
            reverse,down,_,_ = analyze(x,z[::-1])
            np.testing.assert_allclose(h,reverse[::-1],atol=1e-10)
            self.assertAlmostEqual(up[0]-down[0],z[-1]-z[0])
            self.assertGreaterEqual(min(h),min(z))
            self.assertLessEqual(max(h),max(z))

    def test_random_short_slope_controls(self):
        from tools.short_slopes import compare
        for shape in ('flat','long'):
            result = compare(shape,25)
            self.assertEqual(result['active'],0)
            self.assertEqual(*result['all_four'])
        for shape in ('sine','mixed','correlated'):
            old,new = compare(shape,25)['all_four']
            self.assertGreater(new,old)
            self.assertGreaterEqual(new,20)
