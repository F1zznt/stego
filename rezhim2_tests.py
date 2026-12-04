import unittest
from stego.rezhim2 import detect_type, destego

#
# class StegoTest(unittest.TestCase):
#
#     def test_detect_type_png(self):
#         self.assertEqual(detect_type("stego_image.png"), "IMG")
#
#     def test_detect_type_wav(self):
#         self.assertEqual(detect_type("sample-3s.wav"), "WAV")
#
#     def test_lsb(self):
#         self.assertEqual(destego("LSB", "stego_1796129150841_stego.png", "IMG"))
#
#     def test_lsbe(self):
#         self.assertEqual(destego("LSBE", "output\\stego-uq3deco6.png", "IMG"), "тест пройден")
#
#     def test_dct(self):
#         self.assertEqual(destego("DCT", "output\\stego-_fo95fim.png", "IMG"), "тест пройден")
#
#     def test_dwt(self):
#         self.assertEqual(destego("DWT", "output\\stego-xt6_x6b_.png", "IMG"), "тест пройден")
#
#     def test_pvd(self):
#         self.assertEqual(destego("PVD", "output\\stego-qjbc0ts8.png", "IMG"), "тест пройден")
#
#     def test_ss(self):
#         self.assertEqual(destego("SS", "output\\stego-72nn6q6n.png", "IMG"), "тест пройден")
#
#     def test_alsb(self):
#         self.assertEqual(destego("ALSB", "output\\sample-3s_alsb_stego.wav", "WAV"), "тест пройден")


if __name__ == "__main__":
    # unittest.main()
    print(destego("ALSB", "C:\\Users\\fierp\\PycharmProjects\\hseproj1\\output\\sample-3s_alsb_stego.wav", detect_type("C:\\Users\\fierp\\PycharmProjects\\hseproj1\\output\\sample-3s_alsb_stego.wav")))

