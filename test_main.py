"""Проверки главного окна и окна результата с реальными файлами."""

import io
import os
import random
import tempfile
import time
import unittest
import wave
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from main import ALGORITHMS, UI_DIR, StegoApp, load_form, main, parse_args


MESSAGE = "Текст для проверки\nВторая строка."


class MainWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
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
        self.errors = self.enterContext(
            patch.object(self.controller, "show_error"),
        )
        self.controller.window.show()
        self.app.processEvents()

    def run_mode(self, button):
        self.wait_for_mode(button)
        self.assertFalse(self.errors.called, self.errors.call_args)
        self.assertTrue(self.controller.output.isVisible())
        return self.controller.result

    def choose_using_dialog(self, path):
        with patch.object(
            QFileDialog, "getOpenFileName", return_value=(str(path), ""),
        ):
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

    def choose_save_path(self, destination):
        with (
            patch.object(
                QFileDialog, "exec",
                return_value=QFileDialog.DialogCode.Accepted,
            ),
            patch.object(
                QFileDialog, "selectedFiles", return_value=[str(destination)],
            ),
        ):
            QTest.mouseClick(
                self.controller.download_button, Qt.MouseButton.LeftButton,
            )

    def test_image_modes(self):
        for algorithm in ALGORITHMS:
            with self.subTest(algorithm=algorithm):
                output = self.hide(self.image, algorithm)
                self.assertEqual(output.suffix, ".png")
                self.controller.output.close()
                self.choose_using_dialog(output)
                self.assertEqual(
                    self.run_mode(self.controller.find_button), MESSAGE,
                )
                self.controller.output.close()
                self.assertIn(
                    MESSAGE, self.run_mode(self.controller.brute_button),
                )
                self.controller.output.close()

    def test_wav_modes(self):
        output = self.hide(self.audio, "ALSB")
        saved_audio = self.root / "сохранённый.wav"
        self.choose_save_path(saved_audio)
        self.assertEqual(saved_audio.read_bytes(), output.read_bytes())
        self.controller.output.close()
        self.choose_using_dialog(saved_audio)

        self.assertEqual(self.run_mode(self.controller.find_button), MESSAGE)
        self.assertTrue(self.controller.copy_button.isVisible())
        QTest.mouseClick(
            self.controller.copy_button, Qt.MouseButton.LeftButton,
        )
        self.assertEqual(QApplication.clipboard().text(), MESSAGE)
        saved_text = self.root / "результат.txt"
        self.choose_save_path(saved_text)
        self.assertEqual(saved_text.read_text(encoding="utf-8"), MESSAGE)
        self.controller.output.close()
        self.assertIn(MESSAGE, self.run_mode(self.controller.brute_button))

    def test_rejects_empty_message(self):
        self.choose_using_dialog(self.image)
        self.wait_for_mode(self.controller.hide_button)
        self.assert_error(ValueError)
        self.assertFalse(self.controller.output.isVisible())

    def test_select_rejects_unsupported_file(self):
        invalid = self.root / "вход.txt"
        invalid.write_text(MESSAGE, encoding="utf-8")
        self.controller.select_file(str(invalid))
        self.assert_error(ValueError)
        self.assertIsNone(self.controller.path)
        self.assertFalse(self.controller.hide_button.isEnabled())

    def test_find_rejects_empty_audio_payload(self):
        self.choose_using_dialog(self.audio)
        self.wait_for_mode(self.controller.find_button)
        self.assert_error(ValueError)
        self.assertFalse(self.controller.output.isVisible())

    def test_load_form_rejects_missing_file(self):
        with self.assertRaises(RuntimeError):
            load_form(self.root / "missing.ui")

    def test_main_reports_startup_error(self):
        error_log = io.StringIO()
        with (
            patch("main.QApplication", return_value=self.app),
            patch("sys.stderr", error_log),
        ):
            self.assertEqual(main(["--main-ui", "missing.ui"]), 1)
        self.assertIn("Ошибка запуска", error_log.getvalue())

    def assert_error(self, error_type):
        self.errors.assert_called_once()
        self.assertIsInstance(self.errors.call_args.args[0], error_type)


if __name__ == "__main__":
    unittest.main()
