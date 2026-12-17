"""Атака перебором на файл со скрытым сообщением (режим 3)."""

import ast
import inspect
import itertools
import re
import tempfile
import wave
from functools import partial
from pathlib import Path
from typing import Callable

from imagestego import lsb_extract_message
from imagestego.stego_tools import run_stego_batch


class AttackError(Exception):
    """Базовая ошибка модуля."""


class FileNotLoadedError(AttackError):
    """Файл не передан или не читается."""


class UnsupportedFormatError(AttackError):
    """Формат файла не поддерживается."""


class InvalidParameterError(AttackError):
    """Неверный seed или ecc."""


class ExtractionError(AttackError):
    """Одним способом сообщение извлечь не удалось."""


class NothingFoundError(AttackError):
    """Ни один метод не нашёл сообщение."""


IMAGE_METHODS = {"LSB": "lsb", "LSBE": "lsb_edge", "DCT": "dct",
                 "DWT": "dwt", "PVD": "pvd", "SS": "spread_spectrum"}
"""Словарь используемых алгоритмов для изображений."""

AUDIO_METHODS = {"ALSB": "audio_lsb"}
"""Словарь используемых алгоритмов для аудио."""

DEFAULT_SEEDS = [42, None, 0, 1, 123, 1234]
"""Seed, которые проверяются всегда."""

DEFAULT_ECC = [None, 0, 10, 32]
"""Ecc, которые проверяются всегда."""

IMAGE_SIGNATURES = (b"\x89PNG\r\n\x1A\n", b"BM", b"II*\x00", b"MM\x00*",
                    b"\xFF\xD8\xFF")
"""Первые байты PNG, BMP, TIFF и JPEG."""


def attack_bruteforce_params(extract: Callable, seeds: list, passwords: list,
                             eccs: list, stop_on_first: bool = True) -> list:
    """Перебирает seed, пароли и ecc для одного метода.

    Попытка с ExtractionError пропускается. Успешной считается любая
    непустая строка.

    Args:
        extract (Callable): функция extract(seed, password, ecc), возвращает
            текст или бросает ExtractionError.
        seeds (list): значения seed.
        passwords (list): пароли, None значит без пароля.
        eccs (list): значения ecc_nsym.
        stop_on_first (bool): остановиться на первой находке.

    Returns:
        list[dict]: находки с ключами seed, password, ecc и text.
    """
    hits = []
    for seed, password, ecc in itertools.product(seeds, passwords, eccs):
        try:
            text = extract(seed, password, ecc)
        except ExtractionError:
            continue
        if isinstance(text, str) and text:
            hits.append(
                {"seed": seed, "password": password, "ecc": ecc, "text": text}
            )
            if stop_on_first:
                break
    return hits


def _extract_image(method: str, file_path: str, out_dir: str,
                   seed, password, ecc) -> str:
    """Извлекает сообщение из картинки одним методом.

    Метод lsb вызывает lsb_extract_message, остальные run_stego_batch.
    Любой сбой библиотеки превращается в ExtractionError.

    Args:
        method (str): название метода в imagestego, например "dct".
        file_path (str): путь к картинке.
        out_dir (str): папка для временных файлов.
        seed (int | None): seed.
        password (str | None): пароль.
        ecc (int | None): ecc_nsym, None не передаётся.

    Returns:
        str: непустой текст.

    Raises:
        ExtractionError: сообщение не извлечено или пустое.
    """
    try:
        if method == "lsb":
            params = inspect.signature(lsb_extract_message).parameters
            given = {"password": password, "seed": seed, "ecc_nsym": ecc}
            kw = {k: v for k, v in given.items()
                  if v is not None and k in params}
            message = lsb_extract_message(file_path, **kw)["message"]
        else:
            settings = {"seed": seed}
            if ecc is not None:
                settings["ecc_nsym"] = ecc
            rows = run_stego_batch(
                [{"name": Path(file_path).name, "path": file_path}],
                out_dir, method=method, operation="extract",
                settings=settings, password=password,
            )
            row = rows[0] if rows else {}
            if isinstance(row, str):
                row = ast.literal_eval(row)
            message = row.get("message") if row.get("ok", True) else None
    except Exception as exc:
        raise ExtractionError(
            f"Метод {method}: не удалось извлечь сообщение ({exc})"
        ) from exc
    if not message:
        raise ExtractionError(f"Метод {method}: сообщение не найдено")
    return message


def _extract_audio(file_path: str) -> str:
    """Достаёт текст из младших битов WAV-файла.

    Берёт младший бит первого байта каждого отсчёта, собирает байты до
    первого нулевого и декодирует их как UTF-8.

    Args:
        file_path (str): путь к WAV-файлу.

    Returns:
        str: извлечённый текст.

    Raises:
        ExtractionError: файл не читается, глубина звука не 1-4 байта,
            нет данных, нет завершающего нуля или текст не в UTF-8.
    """
    try:
        with wave.open(file_path, "rb") as wav:
            width = wav.getsampwidth()
            frames = wav.readframes(wav.getnframes())
    except (wave.Error, EOFError, OSError) as exc:
        raise ExtractionError(f"Не удалось прочитать WAV: {exc}") from exc
    if width not in (1, 2, 3, 4):
        raise ExtractionError("Неподдерживаемая глубина аудио")
    if not frames:
        raise ExtractionError("Аудиофайл не содержит данных")

    bits = [frames[i] & 1 for i in range(0, len(frames) - width + 1, width)]
    result = bytearray()
    for i in range(0, len(bits) - 7, 8):
        byte = int("".join(map(str, bits[i:i + 8])), 2)
        if byte == 0:
            break
        result.append(byte)
    else:
        raise ExtractionError("Завершающий байт сообщения не найден")
    try:
        return result.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ExtractionError("Байты не являются текстом в UTF-8") from exc


def attack_try_methods(file_path: str, kind: str, seeds: list,
                       passwords: list, eccs: list) -> list:
    """Перебирает все методы для файла нужного типа.

    К каждой находке добавляется ключ method с коротким именем метода.

    Args:
        file_path (str): путь к файлу.
        kind (str): "IMG" для картинок, "WAV" для аудио. Для другого
            значения вернётся пустой список.
        seeds (list): значения seed.
        passwords (list): пароли, None значит без пароля.
        eccs (list): значения ecc_nsym.

    Returns:
        list[dict]: находки с ключами seed, password, ecc, text и method.

    Raises:
        AttackError: не создалась временная папка.
    """
    try:
        temp_dir = tempfile.TemporaryDirectory()
    except OSError as exc:
        raise AttackError(f"Не удалось создать папку: {exc}") from exc
    found = []
    with temp_dir as out_dir:
        extractors = {}
        if kind == "IMG":
            for key, method in IMAGE_METHODS.items():
                extractors[key] = partial(
                    _extract_image, method, file_path, out_dir)
        elif kind == "WAV":
            for key in AUDIO_METHODS:
                extractors[key] = lambda s, p, e: _extract_audio(file_path)
        for key, extract in extractors.items():
            for hit in attack_bruteforce_params(
                    extract, seeds, passwords, eccs):
                found.append({**hit, "method": key})
    return found


def _parse_numbers(text: str, name: str, low=None, high=None) -> list:
    """Превращает введённую строку в список целых чисел.

    Args:
        text (str): числа через запятую или пробел.
        name (str): название параметра для текста ошибки.
        low (int | None): минимум, None без ограничения.
        high (int | None): максимум, None без ограничения.

    Returns:
        list[int]: числа в порядке ввода.

    Raises:
        InvalidParameterError: значение не число или вне границ.
    """
    numbers = []
    for part in [p.strip() for p in re.split("[, ]", text) if p.strip()]:
        try:
            number = int(part)
        except ValueError as exc:
            raise InvalidParameterError(
                f"{name}: «{part}» не является целым числом") from exc
        if (low is not None and number < low) or (
                high is not None and number > high):
            raise InvalidParameterError(
                f"{name}: число {number} вне диапазона {low}..{high}")
        numbers.append(number)
    return numbers


def _detect_kind(file_path: str) -> str:
    """Определяет тип файла по первым байтам.

    Args:
        file_path (str): путь к файлу.

    Returns:
        str: "IMG" для PNG, BMP, TIFF и JPEG, "WAV" для WAV.

    Raises:
        FileNotLoadedError: файл не читается.
        UnsupportedFormatError: формат не поддерживается.
    """
    try:
        with open(file_path, "rb") as f:
            header = f.read(12)
    except OSError as exc:
        raise FileNotLoadedError(f"Не удалось прочитать файл: {exc}") from exc
    if header.startswith(IMAGE_SIGNATURES):
        return "IMG"
    if header.startswith(b"RIFF") and header[8:12] == b"WAVE":
        return "WAV"
    raise UnsupportedFormatError(
        "Расширение файла не поддерживается, мы работаем только с "
        "png, bmp, tiff, jpg, jpeg, wav"
    )


def attack_file(file_path: str, seeds_text: str = "",
                passwords_text: str = "", ecc_text: str = "") -> list:
    """Запускает атаку на файл и возвращает находки.

    Args:
        file_path (str): путь к файлу.
        seeds_text (str): дополнительные seed через запятую или пробел.
        passwords_text (str): пароли через запятую или перевод строки.
        ecc_text (str): дополнительные ecc (0-254) через запятую или
            пробел.

    Returns:
        list[dict]: находки с ключами method, seed, password, ecc и text.

    Raises:
        FileNotLoadedError: файл не передан или не читается.
        InvalidParameterError: неверный seed или ecc.
        UnsupportedFormatError: формат не поддерживается.
        NothingFoundError: сообщение не найдено.
        AttackError: не создалась временная папка.
    """
    if not file_path or not Path(file_path).is_file():
        raise FileNotLoadedError("Файл не загружен")
    seeds = list(dict.fromkeys(
        DEFAULT_SEEDS + _parse_numbers(seeds_text, "seed")))
    eccs = list(dict.fromkeys(
        DEFAULT_ECC + _parse_numbers(ecc_text, "ecc", 0, 254)))
    passwords = [None] + [
        p.strip() for p in re.split("[,\n]", passwords_text) if p.strip()
    ]
    kind = _detect_kind(file_path)
    hits = attack_try_methods(file_path, kind, seeds, passwords, eccs)
    if not hits:
        raise NothingFoundError(
            "Скрытое сообщение не найдено "
            "(файл чистый или неизвестны пароль/seed/параметры)"
        )
    return hits


def attack_run(file_path: str, seeds_text: str = "", passwords_text: str = "",
               ecc_text: str = "") -> str:
    """Запускает атаку и возвращает текст для интерфейса.

    Args:
        file_path (str): путь к файлу.
        seeds_text (str): дополнительные seed через запятую или пробел.
        passwords_text (str): пароли через запятую или перевод строки.
        ecc_text (str): дополнительные ecc (0-254) через запятую или
            пробел.

    Returns:
        str: найденные сообщения или текст ошибки.
    """
    try:
        hits = attack_file(file_path, seeds_text, passwords_text, ecc_text)
        lines = []
        for h in hits:
            pw = ""
            if h["password"] is not None:
                pw = f", пароль: {h['password']}"
            ecc = f", ecc: {h['ecc']}" if h["ecc"] is not None else ""
            lines.append(
                f"[{h['method']}] seed: {h['seed']}{pw}{ecc}\n{h['text']}"
            )
        return "\n\n".join(lines)
    except AttackError as exc:
        return str(exc)
    except Exception as exc:
        return f"Непредвиденная ошибка: {exc}"
