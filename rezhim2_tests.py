import os
import unittest
from stego.rezhim2 import detect_type, destego


class StegoTest(unittest.TestCase):

    def setUp(self):
        self.output_dir = "output"

    def test_detect_type_png(self):
        self.assertEqual(detect_type("stego_image.png"), "IMG")

    def test_detect_type_wav(self):
        self.assertEqual(detect_type("sample-3s.wav"), "WAV")

    def test_destego_lsb_png(self):
        self.assertTrue(
            destego("LSB", "stego_1796129150841_stego.png", "IMG")
        )

    def test_destego_lsbe_png(self):
        path = os.path.join(self.output_dir, "stego-uq3deco6.png")
        self.assertEqual(destego("LSBE", path, "IMG"), "тест пройден")

    def test_destego_dct_png(self):
        path = os.path.join(self.output_dir, "stego-_fo95fim.png")
        self.assertEqual(destego("DCT", path, "IMG"), "тест пройден")

    def test_destego_dwt_png(self):
        path = os.path.join(self.output_dir, "stego-xt6_x6b_.png")
        self.assertEqual(destego("DWT", path, "IMG"), "тест пройден")

    def test_destego_pvd_png(self):
        path = os.path.join(self.output_dir, "stego-qjbc0ts8.png")
        self.assertEqual(destego("PVD", path, "IMG"), "тест пройден")

    def test_destego_ss_png(self):
        path = os.path.join(self.output_dir, "stego-72nn6q6n.png")
        self.assertEqual(destego("SS", path, "IMG"), "тест пройден")

    def test_destego_alsb_wav(self):
        path = os.path.join(self.output_dir, "sample-3s_alsb_stego.wav")
        self.assertEqual(destego("ALSB", path, "WAV"), "тест пройден")


if __name__ == "__main__":
    unittest.main()