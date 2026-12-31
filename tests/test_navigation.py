import unittest
from navigation import pages


class NavigationTests(unittest.TestCase):
    params = (0,0,27830,27830)

    def test_boundary_and_duplicate(self):
        coords = [(x/111320,-y/111320) for x,y in [(-260,-1),(-260,-1),(260,-1)]]
        grid, distances = pages(self.params,coords)
        self.assertAlmostEqual(distances[-1],520)
        for x in (-310,-256,-1,0,256,310):
            for y in (-51,49):
                self.assertEqual(grid[(y//256)*10000+x//256],[-260,-1,520,0,0,520])

    def test_reverse_segments(self):
        grid, distances = pages(self.params,[(0,0),(.001,0),(0,0)])
        self.assertEqual(grid[0],[0,0,111,0,0,111,111,0,-111,0,111,112])
        self.assertAlmostEqual(distances[-1],222.64)

    def test_limit(self):
        with self.assertRaisesRegex(ValueError,'过密'):
            pages(self.params,[(0,0),(.001,0)]*66)


class TrialTests(unittest.TestCase):
    def test_nearest_uses_all_segments(self):
        import numpy as np
        from tools.nav_trials import nearest
        route = np.array([[0,0],[100,0],[100,0],[100,60],[0,60]])
        distances = nearest([[0,54],[50,30],[103,4],[-3,-4]],route)
        np.testing.assert_allclose(distances,[6,30,3,5])

    def test_detour_spacing(self):
        import numpy as np
        from tools.nav_trials import choose
        route = np.array([[i*100,0] for i in range(21)],dtype=float)
        sites = choose(route)
        self.assertEqual(len(sites),10)
        self.assertEqual([row[1]//200 for row in sites],list(range(10)))
        for row in sites:
            self.assertEqual(abs(row[5]),1)
        with self.assertRaises(ValueError):
            choose(route/100)

    def test_wrong_sample(self):
        from pathlib import Path
        from tools.nav_trials import export
        with self.assertRaisesRegex(ValueError,'固定路线'):
            export(Path('demo/route.gpx'),None)


class BranchDrift(unittest.TestCase):
    def test_interpolation_uses_route_distance_not_chord(self):
        import numpy as np
        from unittest.mock import patch
        from tools.nav_trials import jumps
        points = np.array([[0,0],[0,0],[0,400],[300,400],[300,0]],dtype=float)
        with patch('tools.nav_trials.JUMPS',((399,1050),(930,10))):
            np.testing.assert_allclose(jumps(points),[
                [399,1050,0,399,300,50,1,400],
                [930,10,300,170,0,10,300,168]])
            with self.assertRaisesRegex(ValueError,'短于'):
                jumps(points[:-1])

    def test_shortcut(self):
        import numpy as np
        from tools.nav_trials import shortcut
        line = np.array([[0,0],[53000,0]],dtype=float)
        points = shortcut(line)
        self.assertEqual(len(points),27)
        self.assertEqual(points[0],[375,375,0])
        self.assertEqual(points[-1],[51270,51270,0])
        with self.assertRaisesRegex(ValueError,'短于'):
            shortcut(line/2)
        with self.assertRaisesRegex(ValueError,'过近'):
            shortcut(np.array([[0,0],[25800,0],[0,0]],dtype=float))
