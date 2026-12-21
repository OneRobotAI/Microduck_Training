import unittest

from training_studio.deploy_package import JOINT_NAMES
from training_studio.exploration_bridge import ExplorationBridge, RejectedFrame


def bridge(recover=False):
    return ExplorationBridge(JOINT_NAMES, [0.] * 14, [(-1., 1.)] * 14, 2, 2, recover)


def frame(up):
    return [0., 0., 0., 0., 0., -up] + [0.] * 42 + [9.] * 13


class BridgeTests(unittest.TestCase):
    def test_hold_latch_and_reset(self):
        b = bridge()
        for i in range(7):
            obs = b.observe(frame(-1), i/50)
        self.assertEqual(len(obs), 50)
        self.assertEqual(obs[-2:], [.5, 0])
        self.assertEqual(b.observe(frame(1), 7/50)[-2:], [0,0])
        for i in range(8,15):
            obs = b.observe(frame(-1), i/50)
        self.assertEqual(obs[-2:], [1,0])
        for i in range(15,22):
            obs = b.observe(frame(1), i/50)
        self.assertEqual(obs[-2:], [1,1])
        self.assertEqual(b.observe(frame(-1), 22/50)[-2:], [1,0])

    def test_recovery_and_stale_data(self):
        b = bridge(True)
        self.assertEqual(b.observe(frame(1), 0)[-2:], [0,0])
        self.assertEqual(b.observe(frame(1), .02)[-2:], [1,0])
        self.assertEqual(b.action([2.] * 14), [1.] * 14)
        self.assertEqual(b.clips,14)
        with self.assertRaises(RejectedFrame):
            b.observe(frame(1), .1)
        with self.assertRaises(RejectedFrame):
            b.action([0.] * 14)

    def test_invalid_data(self):
        for values in (frame(0),frame(float("nan")),frame(1)[:-1]):
            with self.assertRaises(RejectedFrame):
                bridge().observe(values,0)
        with self.assertRaises(ValueError):
            ExplorationBridge(JOINT_NAMES[::-1], [0.] * 14, [(-1.,1.)]*14, 2, 2, False)
