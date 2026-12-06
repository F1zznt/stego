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

def detect_type(file_path: str) -> str:
    """Определяет тип файла: изображение или WAV."""
    with open(file_path, 'rb') as file:
        header = file.read(12)
    if header.startswith(b"\x89PNG\r\n\x1A\n"):
        return "IMG"
    elif header.startswith((b"II*\x00", b"MM\x00*")):
        return "IMG"
    elif header.startswith(b"\xFF\xD8\xFF"):
        return "IMG"
    elif header.startswith(b"BM"):
        return "IMG"
    elif header.startswith(b"RIFF") and header[8:12] == b"WAVE":
        return "WAV"
    return "Формат файла не поддерживается"

def audio_capacity(file_path: str) -> int:
    """Сколько байт текста (UTF-8) помещается в WAV-файл."""
    with wave.open(file_path, "rb") as wav:
        sample_count = wav.getnframes() * wav.getnchannels()
    return max(sample_count // 8 - 1, 0)

def audio_lsb_embed(
    input_path: str,
    message: str,
    output_path: str
) -> None:
    """Встраивает текст в WAV-файл методом LSB."""
    with wave.open(input_path, "rb") as wav:
        params = wav.getparams()
        sample_width = wav.getsampwidth()
        frames = bytearray(wav.readframes(wav.getnframes()))

    if params.comptype != "NONE":
        raise ValueError("Поддерживается только несжатый PCM WAV")

    if sample_width not in (1, 2, 3, 4):
        raise ValueError("Неподдерживаемая разрядность аудио")

    limit = audio_capacity(input_path)
    payload = message.encode("utf-8") + b"\x00"
    bits = [
        (byte >> shift) & 1
        for byte in payload
        for shift in range(7, -1, -1)
    ]

    if len(payload) - 1 > limit:
        raise ValueError(f"Текст слишком длинный для этого аудиофайла, максимум {limit} байт")

    for i, bit in enumerate(bits):
        byte_index = i * sample_width
        frames[byte_index] = (frames[byte_index] & 254) | bit

    with wave.open(output_path, "wb") as wav_out:
        wav_out.setparams(params)
        wav_out.writeframes(frames)

def unique_path(folder: Path, stem: str, suffix: str) -> Path:
    """Подбирает свободное имя файла, чтобы не затирать прошлые результаты."""
    path = folder / f"{stem}_stego{suffix}"
    number = 1
    while path.exists():
        path = folder / f"{stem}_stego_{number}{suffix}"
        number += 1
    return path