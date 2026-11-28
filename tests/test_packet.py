import struct
import unittest

import numpy as np

from server import pack_channels


class TestPacket(unittest.TestCase):
    def test_two_independent_channels_and_header(self):
        block = np.array([[0.0, 1.0], [-1.0, 0.25], [0.5, -0.5]], dtype=np.float32)
        l, r = pack_channels(block, 27, 12345.0)
        self.assertEqual(struct.unpack("<Id", l[:12]), (27, 12345.0))
        self.assertEqual(struct.unpack("<Id", r[:12]), (27, 12345.0))
        self.assertEqual(np.frombuffer(l[12:], dtype="<i2").tolist(), [0, -32767, 16383])
        self.assertEqual(np.frombuffer(r[12:], dtype="<i2").tolist(), [32767, 8191, -16383])
        self.assertNotEqual(l[12:], r[12:])


if __name__ == '__main__':
    unittest.main()
