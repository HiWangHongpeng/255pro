"""在保存的 fr255 模拟器原尺寸截屏上复算平移和回中结果。"""
from pathlib import Path
import unittest

import numpy as np
from PIL import Image


def frame(name):
    with Image.open(Path(__file__).with_name(name + '.png')) as image:
        if image.size != (260, 260):
            raise ValueError(f'{name} 不是原尺寸截图')
        return np.array(image.convert('RGB'))


def red(image):
    return (image == (255, 0, 0)).all(axis=2)


def marker(image):
    y, x = np.nonzero(red(image))
    if not len(x):
        return None
    return float(x.mean()), float(y.mean())


class Browse(unittest.TestCase):
    def test_position(self):
        # 只去掉两帧任一红点遮住的像素和上下文字区，保留路线、等高线和道路。
        for name in ('old', 'new'):
            first = frame(name + '-east')[52:160]
            last = frame(name + '-pinned')[52:160]
            visible = ~(red(first) | red(last))
            changed = np.count_nonzero(visible & (first != last).any(axis=2))
            self.assertGreater(np.count_nonzero((first == (0, 255, 255)).all(axis=2)), 100)
            start, end = marker(frame(name + '-east')), marker(frame(name + '-pinned'))
            print(name, start, end, '底图变化像素', changed)
            if name == 'new':
                self.assertEqual(changed, 0)
                self.assertLess(end[0], start[0])
                self.assertEqual(start[1], end[1])
            else:
                self.assertGreater(changed, 0)
                self.assertEqual(start, end)

    def test_back(self):
        self.assertEqual(marker(frame('new-south'))[1], marker(frame('new-pinned'))[1] - 24)
        self.assertIsNone(marker(frame('new-zoom')))
        for name in ('new-back', 'new-follow4'):
            self.assertEqual(marker(frame(name)), (130, 130))
        self.assertFalse(np.array_equal(frame('new-back')[52:160], frame('new-follow4')[52:160]))

    def test_outside(self):
        base = frame('new-browse')[90:195]
        for name in ('new-browse', 'new-loss', 'new-regain', 'new-recenter'):
            image = frame(name)
            self.assertIsNone(marker(image))
            self.assertEqual(np.array_equal(image[90:195], base), name != 'new-recenter')


if __name__ == '__main__':
    unittest.main()
