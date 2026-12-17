import unittest
from unittest.mock import patch
import tempfile
from pathlib import Path

import rezhim3 as attack


class TestAttack(unittest.TestCase):

    # Проверка перебора параметров

    def test_bruteforce_success(self):
        def extract(seed, password, ecc):
            return "Секретное сообщение"

        result = attack.attack_bruteforce_params(
            extract, [42], [None], [None]
        )

        self.assertEqual(result[0]["text"], "Секретное сообщение")

    def test_bruteforce_error(self):
        def extract(seed, password, ecc):
            raise attack.ExtractionError("Ошибка")

        result = attack.attack_bruteforce_params(
            extract, [42], [None], [None]
        )

        self.assertEqual(result, [])

    # Проверка ввода чисел

    def test_parse_numbers_success(self):
        result = attack._parse_numbers("10, 20, 30", "seed")

        self.assertEqual(result, [10, 20, 30])

    def test_parse_numbers_error(self):
        with self.assertRaises(attack.InvalidParameterError):
            attack._parse_numbers("abc", "seed")

    # Проверка определения формата файла

    def test_detect_kind_image(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "image.png"
            file.write_bytes(b"\x89PNG\r\n\x1a\n")

            result = attack._detect_kind(str(file))

            self.assertEqual(result, "IMG")

    def test_detect_kind_error(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "file.txt"
            file.write_bytes(b"unknown")

            with self.assertRaises(attack.UnsupportedFormatError):
                attack._detect_kind(str(file))

    # Проверка основной функции

    def test_attack_run_success(self):
        hits = [{
            "method": "LSB",
            "seed": 42,
            "password": None,
            "ecc": None,
            "text": "Привет"
        }]

        with patch.object(attack, "attack_file", return_value=hits):
            result = attack.attack_run("image.png")

        self.assertIn("Привет", result)

    def test_attack_run_error(self):
        with patch.object(
            attack,
            "attack_file",
            side_effect=attack.NothingFoundError("Ничего не найдено")
        ):
            result = attack.attack_run("image.png")

        self.assertEqual(result, "Ничего не найдено")


if __name__ == "__main__":
    unittest.main()