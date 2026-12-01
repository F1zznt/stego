"""Реализация режима 2: На выход подаётся картинка и алгоритм на выход текст"""
from PySide6.QtWidgets import QComboBox
from pathlib import Path
from imagestego import lsb_extract_message
from imagestego.stego_tools import run_stego_batch
import wave
import ast

def get_data(algoBox: QComboBox) -> str:
    algo = algoBox.currentText()
    return algo

def detect_type(file_path: str) -> str:
    with open(file_path, "rb") as file:
        header = file.read(12)

    if header.startswith(b"\x89PNG\r\n\x1A\n"):
        return "IMG"

    elif header.startswith(b"BM"):
        return "IMG"

    elif header.startswith((b"II*\x00", b"MM\x00*")):
        return "IMG"

    elif header.startswith(b"\xFF\xD8\xFF"):
        return "IMG"

    elif header.startswith(b"RIFF") and header[8:12] == b"WAVE":
        return "WAV"

    return "Расширение файла не поддерживается, мы работаем только с png, bmp, tiff, jpg, jpeg, wav"


def audio_lsb_extract(file_path: str) -> str:
    with wave.open(file_path, "rb") as wav:
        # открываем файл, делим на фреймы
        width = wav.getsampwidth()
        frames = wav.readframes(wav.getnframes())

    if width not in (1, 2, 3, 4):
        return "глубина не поддерживается"

    # достаём младшкий бит из сэмпла
    bits = []
    for i in range(0, len(frames), width):
        sample = frames[i:i + width]
        if len(sample) != width:
            break
        bit = sample[0] & 1
        bits.append(bit)

    # собираем биты в байты
    result = bytearray()
    for i in range(0, len(bits) - 7, 8):
        byte_bits = bits[i:i + 8]
        byte = int("".join(map(str, byte_bits)), 2)
        if byte == 0:
            break
        result.append(byte)
        # превращаем байты в слова
    return result.decode("utf-8", errors="replace")

def destego(algo: str, file_path: str, ext: str, seed: int = 42) -> str:
    # преобразуем строчку с выбранным алгоритмом в нужный вид
    algorithms = {
        "LSB": "lsb",
        "LSBE": "lsb_edge",
        "DCT": "dct",
        "DWT": "dwt",
        "PVD": "pvd",
        "SS": "spread_spectrum",
        "ALSB": "audio_lsb"
    }

    # Исключения и ошибки
    if not Path(file_path).is_file():
        return "Файл не загружен"

    if ext == "IMG" and algo == "ALSB":
        return "ALSB предназначен для WAV"

    if ext == "WAV" and algo != "ALSB":
        return f"{algo} предназначен для изображений"

    # Дестега
    if algo == "LSB" and ext == "IMG":
        result = lsb_extract_message(file_path)
        return result["message"]

    if algo == "ALSB" and ext == "WAV":
        try:
            return audio_lsb_extract(file_path)

        except Exception as e:
            return f"Ошибка извлечения аудио: {e}"

    name = Path(file_path).name
    if ext == "IMG":
        row = run_stego_batch([{"name": name, "path": file_path}],
            "./output",
            method=algorithms[algo],
            operation="extract",
            settings={"seed": seed}
        )

        if not row:
            return "Нет текста"
        try:
            return ast.literal_eval(str(row[0]))["message"]
        except Exception as e:
            return "Неверный алгоритм"