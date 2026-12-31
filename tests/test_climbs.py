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
