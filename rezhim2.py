"""Реализация режима 2: на вход подаётся файл, на выходе получается текст."""
from PySide6.QtWidgets import QComboBox
from pathlib import Path
from imagestego import lsb_extract_message
from imagestego.stego_tools import run_stego_batch
import wave
import ast


ERROR_MESSAGE = "Ошибка, что-то пошло не так" # Выводим вместо извлечённого текста, если вылезла какая то ошибка во время извлечения.
def detect_type(file_path: str) -> str:
    """Определяет тип файла по его мэджик байтам."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError("Файл не найден")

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


def audio_lsb_extract(file_path: str) -> str:
    """Извлекает сообщение из WAV методом LSB."""
    with wave.open(file_path, "rb") as wav:
        width = wav.getsampwidth()
        frames = wav.readframes(wav.getnframes())

    if width not in (1, 2, 3, 4):
        raise ValueError("Неподдерживаемая глубина аудио")

    bits = []
    for i in range(0, len(frames), width):
        sample = frames[i:i + width]
        if len(sample) != width:
            break

        bit = sample[0] & 1
        bits.append(bit)

    result = bytearray()
    for i in range(0, len(bits) - 7, 8):
        byte_bits = bits[i:i + 8]
        byte = int("".join(map(str, byte_bits)), 2)

        if byte == 0:
            break

        result.append(byte)
    return result.decode("utf-8", errors="replace")


def destego(algoBox: QComboBox, file_path: str, ext: str, seed: int = 42) -> str:
    """Извлекает скрытое сообщение из изображения или аудио."""
    try:
        algo = algoBox.currentText()
        algorithms = {
            "LSB": "lsb",
            "LSBE": "lsb_edge",
            "DCT": "dct",
            "DWT": "dwt",
            "PVD": "pvd",
            "SS": "spread_spectrum",
            "ALSB": "audio_lsb"
        }
        if not Path(file_path).is_file():
            raise FileNotFoundError("Файл не загружен")
        if algo not in algorithms:
            raise ValueError("Неизвестный алгоритм")
        if ext not in ("IMG", "WAV"):
            raise ValueError("Неизвестный тип файла")
        if ext == "IMG" and algo == "ALSB":
            raise ValueError("ALSB предназначен для WAV")
        if ext == "WAV" and algo != "ALSB":
            raise ValueError("Алгоритм предназначен для изображений")

        # Извлечение сообщения из изображения методом LSB
        if algo == "LSB" and ext == "IMG":
            result = lsb_extract_message(file_path)
            if not isinstance(result, dict):
                raise ValueError("Некорректный результат извлечения")

            message = result.get("message")
            if not isinstance(message, str):
                raise ValueError("Сообщение не найдено")
            return message

        # Извлечение сообщения из WAV
        if algo == "ALSB" and ext == "WAV":
            return audio_lsb_extract(file_path)

        # Извлечение сообщения остальными алгоритмами
        name = Path(file_path).name
        row = run_stego_batch(
            [{"name": name, "path": file_path}],
            "./output",
            method=algorithms[algo],
            operation="extract",
            settings={"seed": seed}
        )

        if not row:
            raise ValueError("Текст не найден")

        result = ast.literal_eval(str(row[0]))
        if not isinstance(result, dict):
            raise ValueError("Некорректный результат извлечения")

        message = result.get("message")
        if not isinstance(message, str):
            raise ValueError("Сообщение не найдено")
        return message
    except Exception:
        return ERROR_MESSAGE