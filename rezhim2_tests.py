import os
import unittest
from stego.rezhim2 import detect_type, destego


class StegoTest(unittest.TestCase):

    def setUp(self):
        self.output_dir = "tests"

    def test_detect_type_png(self):
        self.assertEqual(detect_type("stego/stego/tests/АВТОМАТ.png"), "IMG")

    def test_detect_type_wav(self):
        self.assertEqual(detect_type("stego/stego/tests/sample-3s.wav"), "WAV")

    def test_destego_lsb_png(self):
        self.assertTrue(destego("LSB", "stego/stego/tests/АВТОМАТ_LSB.png", "IMG"))

    def test_destego_lsbe_png(self):
        path = os.path.join(self.output_dir, "АВТОМАТ_LSBE.png")
        self.assertEqual(destego("LSBE", path, "IMG"), "тест пройден")

    def test_destego_dct_png(self):
        path = os.path.join(self.output_dir, "РОНАЛДУ_БИЗОН_DCT.png")
        self.assertEqual(destego("DCT", path, "IMG"), "тест пройден")

    def test_destego_dwt_png(self):
        path = os.path.join(self.output_dir, "РОНАЛДУ_БИЗОН_DWT.png")
        self.assertEqual(destego("DWT", path, "IMG"), "тест пройден")

    def test_destego_pvd_png(self):
        path = os.path.join(self.output_dir, "ОДОБРЕН_PVD.png")
        self.assertEqual(destego("PVD", path, "IMG"), "тест пройден")

    def test_destego_ss_png(self):
        path = os.path.join(self.output_dir, "ОДОБРЕН_SS.png")
        self.assertEqual(destego("SS", path, "IMG"), "тест пройден")

    def test_destego_alsb_wav(self):
        path = os.path.join(self.output_dir, "sample-3s_alsb_stego.wav")
        self.assertEqual(destego("ALSB", path, "WAV"), "пасхалкооо")


if __name__ == "__main__":
    unittest.main()
