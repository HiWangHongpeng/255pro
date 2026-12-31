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
