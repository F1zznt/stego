"""Реализация режима 1: на вход подаётся картинка или WAV, алгоритм и текст, на выход путь к файлу со спрятанным текстом"""
from pathlib import Path
from PySide6.QtWidgets import QComboBox, QLineEdit
from imagestego import lsb_embed_message
from imagestego.stego_tools import run_stego_batch
import wave
import os

ALGORITHMS = {
    "LSB": "lsb",
    "LSBE": "lsb_edge",
    "DCT": "dct",
    "DWT": "dwt",
    "PVD": "pvd",
    "SS": "spread_spectrum",
    "ALSB": "audio_lsb"
}

OUTPUT_DIR = Path("./output")

def get_data(algoBox: str | QComboBox, textBox: str | QLineEdit) -> tuple:
    """
    Args:
        algoBox (str | QComboBox): название алгоритма
        textBox (str | QLineEdit): введенный текст
    Returns:
        tuple[str, str]: кортеж из названия алгоритма и текста.
    """
    algo = algoBox.currentText() if isinstance(algoBox, QComboBox) else algoBox

    if isinstance(textBox, str):
        text = textBox
    elif hasattr(textBox, "toPlainText"):
        text = textBox.toPlainText()
    else:
        text = textBox.text()
    return algo, text

def check_file(file_path: str) -> str:
    """
    Args:
        file_path (str): путь к проверяемому файлу.
    Returns:
        str: сообщение об ошибке, если файл не прошёл проверку,
            или пустая строка, если файл доступен для чтения.
    Raises:
        OSError: ошибка при обращении к файлу или получении его свойств.
    """
    path = Path(file_path)
    if not path.is_file():
        return "Файл не загружен"
    if path.stat().st_size == 0:
        return "Файл пустой"
    if not os.access(path, os.R_OK):
        return "Нет доступа к файлу"
    return ""

def detect_type(file_path: str) -> str:
    """
    Args:
        file_path (str): путь к файлу, тип которого необходимо определить.
    Returns:
        str: тип файла ("IMG" для изображения, "WAV" для аудио)
            или сообщение о неподдерживаемом формате.
    Raises:
        OSError: ошибка при открытии или чтении файла.
    """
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
    """
    Args:
        file_path (str): путь к WAV-файлу.
    Returns:
        int: максимальное количество байт текста UTF-8,
            которое можно встроить в аудиофайл без учёта
            завершающего нулевого байта.
    Raises:
        wave.Error: файл не является корректным WAV-файлом.
        OSError: ошибка при открытии или чтении файла.
    """
    with wave.open(file_path, "rb") as wav:
        sample_count = wav.getnframes() * wav.getnchannels()
    return max(sample_count // 8 - 1, 0)

def audio_lsb_embed(
    input_path: str,
    message: str,
    output_path: str
) -> None:
    """
    Args:
        input_path (str): путь к исходному WAV-файлу.
        message (str): текст, который необходимо встроить.
        output_path (str): путь для сохранения WAV-файла со скрытым текстом.
    Returns:
        None: функция сохраняет результат в указанный файл.
    Raises:
        ValueError: WAV-файл использует неподдерживаемое сжатие,
            неподдерживаемую разрядность или текст превышает
            доступную вместимость аудиофайла.
        wave.Error: ошибка при чтении или обработке WAV-файла.
        OSError: ошибка при открытии или сохранении файла.
    """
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
    """
    Args:
        folder (Path): папка для сохранения результата.
        stem (str): исходное имя файла без расширения.
        suffix (str): расширение выходного файла.
    Returns:
        Path: свободный путь для нового файла. Если файл
            с исходным именем уже существует, подбирается
            имя с числовым индексом.
    Raises:
        OSError: ошибка при проверке существования файлов.
    """
    path = folder / f"{stem}_stego{suffix}"
    number = 1
    while path.exists():
        path = folder / f"{stem}_stego_{number}{suffix}"
        number += 1
    return path

def stego(algoBox: str | QComboBox, file_path: str, ext: str,
          textBox: str | QLineEdit, seed: int = 42) -> str:
    """
    Args:
        algoBox (str | QComboBox): название алгоритма
        file_path (str): путь к исходному изображению или WAV-файлу.
        ext (str): тип исходного файла ("IMG" или "WAV").
        textBox (str | QLineEdit): введенный текст
        seed (int): начальное значение генератора случайных чисел
            для алгоритмов, использующих seed. По умолчанию 42.
    Returns:
        str: путь к файлу со встроенным текстом или сообщение
            об ошибке, если встраивание не удалось.
    """
    algo, text = get_data(algoBox, textBox)

    error = check_file(file_path)
    if error:
        return error

    if ext not in ("IMG", "WAV"):
        return ext

    if ext == "IMG" and algo == "ALSB":
        return "ALSB предназначен для WAV"

    if ext == "WAV" and algo != "ALSB":
        return f"{algo} предназначен для изображений"

    text = text.strip()
    if not text:
        return "Введите текст"

    name = Path(file_path).name
    stem = Path(file_path).stem

    # Встраивание в аудио
    if algo == "ALSB" and ext == "WAV":
        try:
            result = str(unique_path(OUTPUT_DIR, stem, ".wav"))
            audio_lsb_embed(file_path, text, result)
            return result
        except Exception as e:
            return f"Ошибка встраивания аудио: {e}"

    # Встраивание остальными алгоритмами
    try:
        rows = run_stego_batch(
            [{"name": name, "path": file_path}],
            str(OUTPUT_DIR),
            method=ALGORITHMS[algo],
            operation="embed",
            message=text,
            settings={"seed": seed}
        )
        if not rows:
            return "Не удалось встроить текст"

        info = rows[0] if isinstance(rows[0], dict) else {}
        result = info.get("output_path")

        if not result:
            return "Не удалось получить путь к готовому файлу"

        return str(result)

    except Exception as e:
        return f"Ошибка встраивания: {e}"