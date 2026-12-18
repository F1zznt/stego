"""Реализация режима 2: на вход подаётся файл, на выходе получается текст."""
from PySide6.QtWidgets import QComboBox
from pathlib import Path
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
    """Проверяет существование, размер и доступность файла.

    Args:
        file_path (str): Путь к проверяемому файлу.

    Returns:
        Path: Объект Path, указывающий на проверенный файл.

    Raises:
        FileNotFoundError: Если файл не существует или не является файлом.
        ValueError: Если файл пустой.
        OSError: Если файл невозможно открыть или прочитать.
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError("Файл не найден")
    if path.stat().st_size == 0:
        raise ValueError("Файл пустой")
    with open(path, "rb") as file: # Проверка на небитость (возможность чтения без ошибок)
        file.read(1)
    return path


def detect_type(file_path: str) -> str:
    """Определяет категорию файла по его сигнатуре (магическим байтам).

    Args:
        file_path (str): Путь к проверяемому файлу.

    Returns:
        str: Тип файла: IMG для изображений или WAV для аудиофайлов.

    Raises:
        FileNotFoundError: Если файл не существует.
        ValueError: Если файл пустой или имеет неподдерживаемый формат.
        OSError: Если файл невозможно прочитать.
    """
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


def detect_image_format(path) -> str:
    """Определяет по расширению является ли картинка жпегом.

    Проверяет расширение файла и возвращает его

    Args:
        path: Путь к файлу. Может быть строкой или объектом pathlib.Path.

    Returns:
        str: Строка 'jpeg', если расширение файла соответствует формату JPEG.
    """
    ext = Path(path).suffix.lower()
    if ext in {".jpg", ".jpeg"}:
        return "JPEG"
    return "IMG"


def extract_message(result) -> str:
    """Извлекает текстовое сообщение из результата работы алгоритма.

    Если результат представлен строкой, преобразует его в словарь
    с помощью ast.literal_eval().

    Args:
        result: Результат работы алгоритма извлечения. Может быть
            словарём или строковым представлением словаря.

    Returns:
        str: Извлечённое текстовое сообщение.

    Raises:
        ValueError: Если результат имеет некорректный формат,
            сообщение отсутствует или является пустым.
        SyntaxError: Если строка содержит некорректное выражение.
    """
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
    """Получает младшие биты аудиосэмплов WAV-файла.

    Для каждого сэмпла извлекается младший бит первого байта.
    Неполный последний сэмпл пропускается.

    Args:
        frames (bytes): Байтовая последовательность аудиоданных.
        width (int): Размер одного аудиосэмпла в байтах.

    Returns:
        list: Список извлечённых битов (0 и 1).

    Raises:
        ValueError: Если ширина сэмпла равна нулю.
    """
    bits = []
    for i in range(0, len(frames), width):
        sample = frames[i:i + width]
        if len(sample) != width:
            break

        bit = sample[0] & 1
        bits.append(bit)
    return bits


def bits_to_bytes(bits: list) -> bytes:
    """Преобразует последовательность битов в байтовую строку.

    Каждые восемь бит объединяются в один байт.
    Нулевой байт используется как признак окончания сообщения
    и не включается в возвращаемый результат.

    Args:
        bits (list): Последовательность битов для преобразования.

    Returns:
        bytes: Полученная последовательность байтов без завершающего нуля.

    Raises:
        ValueError: Если завершающий нулевой байт не найден.
    """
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
    """Извлекает текстовое сообщение из WAV-файла методом LSB.

    Считывает аудиоданные, извлекает младшие биты сэмплов,
    преобразует их в байты и декодирует результат в UTF-8.

    Args:
        file_path (str): Путь к WAV-файлу.

    Returns:
        str: Извлечённое текстовое сообщение.

    Raises:
        ValueError: Если глубина аудио не поддерживается,
            отсутствуют аудиоданные или завершающий байт сообщения.
        wave.Error: Если WAV-файл имеет некорректную структуру.
        UnicodeDecodeError: Если сообщение невозможно декодировать в UTF-8.
        OSError: Если файл невозможно открыть.
    """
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


def check_algorithm(algo: str, ext: str):
    """Проверяет совместимость алгоритма с типом входного файла.

    Для изображений разрешены алгоритмы из словаря ALGORITHMS.
    Для WAV-файлов разрешён только алгоритм ALSB.

    Args:
        algo (str): Название используемого алгоритма.
        ext (str): Категория входного файла (IMG или WAV).

    Returns:
        None: Функция ничего не возвращает.

    Raises:
        ValueError: Если алгоритм несовместим с типом файла,
            алгоритм неизвестен или тип файла не поддерживается.
    """
    if ext == "WAV":
        if algo != "ALSB":
            raise ValueError("Для WAV предназначен только ALSB")
    elif ext == "IMG":
        if algo == "ALSB":
            raise ValueError("ALSB предназначен только для WAV")
    else:
        raise ValueError("Неизвестный тип файла")


def extract_image(file_path: str, algo: str) -> str:
    """Извлекает скрытое сообщение из изображения.

    Передаёт изображение библиотеке imagestego для выполнения
    операции извлечения с использованием выбранного алгоритма.

    Args:
        file_path (str): Путь к изображению.
        algo (str): Название алгоритма извлечения.

    Returns:
        str: Извлечённое текстовое сообщение.

    Raises:
        KeyError: Если алгоритм отсутствует в словаре ALGORITHMS.
        ValueError: Если сообщение не найдено или результат некорректен.
        Exception: Если библиотека imagestego завершает операцию
            с ошибкой.
    """
    name = Path(file_path).name
    for seed in range(101):
        try:
            row = run_stego_batch(
                [{"name": name, "path": file_path}],
                "./output",
                method=ALGORITHMS[algo],
                operation="extract",
                settings={"seed": seed}
            )
            if row:
                msg = extract_message(row[0])
                if msg:
                    return msg
        except Exception:
            continue

    raise ValueError("Текст не найден")

def destego(algoBox: str | QComboBox, file_path: str, ext: str, seed: int = 42) -> str:
    """Извлекает скрытое сообщение из изображения или WAV-файла.

    Получает выбранный алгоритм, проверяет входной файл
    и совместимость алгоритма с его типом. Для WAV использует
    извлечение методом LSB, для изображений — библиотеку imagestego.

    Args:
        algoBox (str | QComboBox): Название алгоритма или элемент
            интерфейса QComboBox, содержащий его название.
        file_path (str): Путь к входному файлу.
        ext (str): Тип входного файла (IMG или WAV).
        seed (int, optional): Начальное значение генератора
            случайных чисел. По умолчанию 42.

    Returns:
        str: Извлечённое сообщение или ERROR_MESSAGE при ошибке.

    Raises:
        Исключения внутренних функций перехватываются внутри
        функции и не передаются вызывающему коду.
    """
    try:
        path = check_file(file_path)
        if isinstance(algoBox, QComboBox):
            algo = algoBox.currentText()
        else:
            algo = algoBox

        check_algorithm(algo, ext)
        if ext == "WAV":
            return audio_lsb_extract(str(path))
        return extract_image(str(path), algo, seed)
    except Exception as e:
        print(e)
        return ERROR_MESSAGE
