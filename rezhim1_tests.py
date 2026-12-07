import unittest
from pathlib import Path
import os

from stego.rezhim1 import detect_type, stego
os.chdir(os.path.dirname(os.path.abspath(__file__)))   # ← новая строка
class StegoTest(unittest.TestCase):

    def test_detect_type_png(self):
        self.assertEqual(detect_type("test_image.png"), "IMG")


    def test_detect_type_wav(self):
        self.assertEqual(detect_type("test_audio.wav"), "WAV")


    def test_lsb(self):
        result = stego("LSB", "test_image.png", "IMG", "тест пройден")
        self.assertTrue(Path(result).is_file(), result)


    def test_lsbe(self):
        result = stego("LSBE", "test_image.png", "IMG", "тест пройден")
        self.assertTrue(Path(result).is_file(), result)


    def test_dct(self):
        result = stego("DCT", "test_image.png", "IMG", "тест пройден")
        self.assertTrue(Path(result).is_file(), result)


    def test_dwt(self):
        result = stego("DWT", "test_image.png", "IMG", "тест пройден")
        self.assertTrue(Path(result).is_file(), result)


    def test_pvd(self):
        result = stego("PVD", "test_image.png", "IMG", "тест пройден")
        self.assertTrue(Path(result).is_file(), result)


    def test_ss(self):
        result = stego("SS", "test_image.png", "IMG", "тест пройден")
        self.assertTrue(Path(result).is_file(), result)


    def test_alsb(self):
        result = stego("ALSB", "test_audio.wav", "WAV", "тест пройден")
        self.assertTrue(Path(result).is_file(), result)


if __name__ == "__main__":
    unittest.main()