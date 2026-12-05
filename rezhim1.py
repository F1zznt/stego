"""Реализация режима 1: на вход подаётся картинка или WAV, алгоритм и текст, на выход путь к файлу со спрятанным текстом"""
from pathlib import Path
from PySide6.QtWidgets import QComboBox, QLineEdit
from imagestego import lsb_embed_message
from imagestego.stego_tools import run_stego_batch
import wave

ALGORITHMS = {
    "LSB": "lsb",
    "LSBE": "lsb_edge",
    "DCT": "dct",
    "DWT": "dwt",
    "PVD": "pvd",
    "SS": "spread_spectrum",
    "ALSB": "audio_lsb"
}

def get_data(algoBox: str | QComboBox, textBox: str | QLineEdit) -> tuple:
    """Берёт алгоритм и текст из Qt-виджетов (или принимает готовые строки)."""
    algo = algoBox.currentText() if isinstance(algoBox, QComboBox) else algoBox

    if isinstance(textBox, str):
        text = textBox
    elif hasattr(textBox, "toPlainText"):
        text = textBox.toPlainText()
    else:
        text = textBox.text()
    return algo, text