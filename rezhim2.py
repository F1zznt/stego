"""Реализация режима 2: на вход подаётся файл, на выходе получается текст."""
from PySide6.QtWidgets import QComboBox
from pathlib import Path
from imagestego import lsb_extract_message
from imagestego.stego_tools import run_stego_batch
import wave
import ast


ERROR_MESSAGE = "Ошибка, что-то пошло не так" # вернуть юзеру, если ничего не прокатит или код упадёт с ошибкой
ALGORITHMS = {
    "LSB": "lsb",
    "LSBE": "lsb_edge",
    "DCT": "dct",
    "DWT": "dwt",
    "PVD": "pvd",
    "SS": "spread_spectrum"
} # Словарь используемых алгоритмов


def check_file(file_path: str) -> Path:
    """Проверяет существование, размер и доступность файла."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError("Файл не найден")
    if path.stat().st_size == 0:
        raise ValueError("Файл пустой")
    with open(path, "rb") as file: # Проверка на небитость (возможность чтения без ошибок)
        file.read(1)
    return path


def detect_type(file_path: str) -> str:
    """Определяет тип файла по его мэджик байтам."""
    path = check_file(file_path)
    with open(path, "rb") as file:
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
    raise ValueError("Неподдерживаемый формат файла")


def detect_image_format(file_path: str) -> str:
    """Определяет конкретный формат изображения."""
    path = check_file(file_path)
    with open(path, "rb") as file:
        header = file.read(12)

    if header.startswith(b"\x89PNG\r\n\x1A\n"):
        return "PNG"
    elif header.startswith(b"BM"):
        return "BMP"
    elif header.startswith((b"II*\x00", b"MM\x00*")):
        return "TIFF"
    elif header.startswith(b"\xFF\xD8\xFF"):
        return "JPEG"
    raise ValueError("Формат изображения не поддерживается")


def extract_message(result) -> str:
    """Проверяет результат извлечения и получает сообщение."""
    if isinstance(result, str):
        result = ast.literal_eval(result)
    if not isinstance(result, dict):
        raise ValueError("Некорректный результат извлечения")

    message = result.get("message")
    if not isinstance(message, str):
        raise ValueError("Сообщение не найдено")
    if not message:
        raise ValueError("Извлечённое сообщение пустое")
    return message


def get_audio_bits(frames: bytes, width: int) -> list:
    """Получает младшие биты сэмплов."""
    bits = []
    for i in range(0, len(frames), width):
        sample = frames[i:i + width]
        if len(sample) != width:
            break

        bit = sample[0] & 1
        bits.append(bit)
    return bits


def bits_to_bytes(bits: list) -> bytes:
    """Собирает последовательность битов в байты."""
    result = bytearray()
    nullbait = False
    for i in range(0, len(bits) - 7, 8):
        byte_bits = bits[i:i + 8]
        byte = int("".join(map(str, byte_bits)), 2)

        if byte == 0:
            nullbait = True
            break
        result.append(byte)
    if not nullbait:
        raise ValueError("Завершающий байт сообщения не найден")
    return bytes(result)


def audio_lsb_extract(file_path: str) -> str:
    """Извлекает сообщение из WAV методом LSB."""
    with wave.open(file_path, "rb") as wav:
        width = wav.getsampwidth()
        frames = wav.readframes(wav.getnframes())

    if width not in (1, 2, 3, 4):
        raise ValueError("Неподдерживаемая глубина аудио")
    if not frames:
        raise ValueError("Аудиофайл не содержит данных")

    bits = get_audio_bits(frames, width)
    result = bits_to_bytes(bits)
    return result.decode("utf-8", errors="strict")


def check_algorithm(algo: str, ext: str, image_format: str = ""):
    """Проверка алгоритма на тип файла"""
    if ext == "WAV":
        if algo != "ALSB":
            raise ValueError("Для WAV предназначен только ALSB")
    elif ext == "IMG":
        if algo == "ALSB":
            raise ValueError("ALSB предназначен только для WAV")
        if algo == "LSB" and image_format != "JPEG":
            raise ValueError("LSB предназначен только для JPG/JPEG")
        if algo != "LSB" and image_format not in ("PNG", "BMP", "TIFF"):
            raise ValueError("Формат не поддерживается этим алгоритмом")
        if algo not in ALGORITHMS:
            raise ValueError("Неизвестный алгоритм")
    else:
        raise ValueError("Неизвестный тип файла")


def extract_image(file_path: str, algo: str, image_format: str, seed: int) -> str:
    """Извлекает сообщение из изображения."""
    if algo == "LSB":
        result = lsb_extract_message(file_path)
        return extract_message(result)

    name = Path(file_path).name
    row = run_stego_batch(
        [{"name": name, "path": file_path}],
        "./output",
        method=ALGORITHMS[algo],
        operation="extract",
        settings={"seed": seed}
    )
    if not row:
        raise ValueError("Текст не найден")
    return extract_message(row[0])


def destego(algoBox: str | QComboBox, file_path: str, ext: str, seed: int = 42) -> str:
    """Извлекает сообщение из изображения или аудио."""
    try:
        path = check_file(file_path)
        if isinstance(algoBox, QComboBox):
            algo = algoBox.currentText()
        else:
            algo = algoBox

        img_type = ""
        if ext == "IMG":
            img_type = detect_image_format(str(path))

        check_algorithm(algo, ext, img_type)

        if ext == "WAV":
            return audio_lsb_extract(str(path))
        return extract_image(str(path), algo, img_type, seed)
    except Exception:
        return ERROR_MESSAGE