"""Проверки главного окна и окна результата с реальными файлами."""

import os
import random
import tempfile
import time
import unittest
import wave
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from main import ALGORITHMS, StegoApp


MESSAGE = "Текст для проверки\nВторая строка."


class MainWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(chdir(self.root))
        (self.root / "output").mkdir()
        self.image = self.root / "изображение.png"
        self.audio = self.root / "звук.wav"
        pixels = random.Random(30).randbytes(256 * 256 * 3)
        Image.frombytes("RGB", (256, 256), pixels).save(self.image)
        with wave.open(str(self.audio), "wb") as file:
            file.setparams((2, 3, 8000, 0, "NONE", "not compressed"))
            file.writeframes(bytes(8000 * 6))

        self.controller = StegoApp(self.root)
        self.addCleanup(self.controller.window.close)
        self.addCleanup(self.controller.output.close)
        self.errors = self.enterContext(patch.object(self.controller, "show_error"))
        self.controller.window.show()
        self.app.processEvents()

    def run_mode(self, button):
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        deadline = time.monotonic() + 15
        while self.controller.job is not None and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertIsNone(self.controller.job, "Обработка не завершилась")
        self.assertFalse(self.errors.called, self.errors.call_args)
        self.assertTrue(self.controller.output.isVisible())
        return self.controller.result

    def choose_using_dialog(self, path):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            QTest.mouseClick(self.controller.media, Qt.MouseButton.LeftButton)
        self.assertEqual(self.controller.path, path)

    def hide(self, path, algorithm):
        self.choose_using_dialog(path)
        self.controller.algorithms.setCurrentText(algorithm)
        self.controller.message.setPlainText(MESSAGE)
        output = self.run_mode(self.controller.hide_button)
        self.assertTrue(output.is_file())
        self.assertTrue(self.controller.output_media.isVisible())
        self.assertFalse(self.controller.copy_button.isVisible())
        return output

    def save_result(self, destination):
        with patch.object(QFileDialog, "exec", return_value=QFileDialog.DialogCode.Accepted):
            with patch.object(QFileDialog, "selectedFiles", return_value=[str(destination)]):
                QTest.mouseClick(self.controller.download_button, Qt.MouseButton.LeftButton)
        self.assertTrue(destination.is_file())

    def test_select_by_click(self):
        self.assertFalse(self.controller.hide_button.isEnabled())
        self.assertFalse(self.controller.media.acceptDrops())
        self.choose_using_dialog(self.image)
        self.assertTrue(self.controller.hide_button.isEnabled())
        self.assertFalse(self.controller.media.pixmap().isNull())

    def test_image_modes(self):
        for algorithm in ALGORITHMS:
            with self.subTest(algorithm=algorithm):
                output = self.hide(self.image, algorithm)
                self.assertEqual(output.suffix, ".png")
                self.controller.output.close()
                self.choose_using_dialog(output)
                self.assertEqual(self.run_mode(self.controller.find_button), MESSAGE)
                self.controller.output.close()
                self.assertIn(MESSAGE, self.run_mode(self.controller.brute_button))
                self.controller.output.close()

    def test_jpeg_carrier(self):
        jpeg = self.root / "Фото.jpg"
        with Image.open(self.image) as image:
            image.save(jpeg)
        output = self.hide(jpeg, "LSB")
        self.assertEqual(self.controller.algorithms.count(), 1)
        self.controller.output.close()
        self.choose_using_dialog(output)
        self.assertEqual(self.run_mode(self.controller.find_button), MESSAGE)

    def test_wav_modes_and_result_actions(self):
        output = self.hide(self.audio, "ALSB")
        saved_audio = self.root / "сохранённый.wav"
        self.save_result(saved_audio)
        self.assertEqual(saved_audio.read_bytes(), output.read_bytes())
        self.controller.output.close()
        self.choose_using_dialog(saved_audio)

        self.assertEqual(self.run_mode(self.controller.find_button), MESSAGE)
        self.assertTrue(self.controller.copy_button.isVisible())
        QTest.mouseClick(self.controller.copy_button, Qt.MouseButton.LeftButton)
        self.assertEqual(QApplication.clipboard().text(), MESSAGE)
        saved_text = self.root / "результат.txt"
        self.save_result(saved_text)
        self.assertEqual(saved_text.read_text(encoding="utf-8"), MESSAGE)
        self.controller.output.close()
        self.assertIn(MESSAGE, self.run_mode(self.controller.brute_button))

    def test_rejects_empty_message(self):
        self.choose_using_dialog(self.image)
        QTest.mouseClick(self.controller.hide_button, Qt.MouseButton.LeftButton)
        self.errors.assert_called_once()
        self.assertIsNone(self.controller.job)
        self.assertFalse(self.controller.output.isVisible())


if __name__ == "__main__":
    unittest.main()
