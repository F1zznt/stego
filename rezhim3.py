
import inspect
import itertools
import tempfile
import wave
from pathlib import Path
from typing import Callable, Optional

from imagestego import lsb_extract_message
from imagestego.stego_tools import run_stego_batch

IMAGE_METHODS = {
    "LSB": "lsb",
    "LSBE": "lsb_edge",
    "DCT": "dct",
    "DWT": "dwt",
    "PVD": "pvd",
    "SS": "spread_spectrum",
}
AUDIO_METHODS = {"ALSB": "audio_lsb"}

DEFAULT_SEEDS = [42, None, 0, 1, 123, 1234]
DEFAULT_ECC = [None, 0, 10, 32]


def attack_bruteforce_params(extract: Callable, seeds: list, passwords: list,
                             eccs: list, stop_on_first: bool = True) -> list:
    hits = []
    for seed, password, ecc in itertools.product(seeds, passwords, eccs):
        try:
            text = extract(seed, password, ecc)
        except Exception:
            continue
        if isinstance(text, str) and text:
            hits.append({"seed": seed, "password": password, "ecc": ecc, "text": text})
            if stop_on_first:
                break
    return hits


def _extract_image(method: str, file_path: str, out_dir: str,
                   seed, password, ecc) -> Optional[str]:
    if method == "lsb":
        params = inspect.signature(lsb_extract_message).parameters
        kw = {}
        if password is not None and "password" in params:
            kw["password"] = password
        if seed is not None and "seed" in params:
            kw["seed"] = seed
        if ecc is not None and "ecc_nsym" in params:
            kw["ecc_nsym"] = ecc
        return lsb_extract_message(file_path, **kw)["message"]

    settings = {"seed": seed}
    if ecc is not None:
        settings["ecc_nsym"] = ecc

    rows = run_stego_batch(
        [{"name": Path(file_path).name, "path": file_path}],
        out_dir, method=method, operation="extract", settings=settings,
        password=password,
    )
    if not rows:
        return None
    row = rows[0]
    if isinstance(row, str):
        import ast
        row = ast.literal_eval(row)
    if not row.get("ok", True) or "message" not in row:
        return None
    return row["message"]


def _extract_audio(file_path: str) -> str:
    with wave.open(file_path, "rb") as wav:
        width = wav.getsampwidth()
        frames = wav.readframes(wav.getnframes())

    if width not in (1, 2, 3, 4):
        raise ValueError("Неподдерживаемая глубина аудио")
    if not frames:
        raise ValueError("Аудиофайл не содержит данных")

    bits = []
    for i in range(0, len(frames), width):
        sample = frames[i:i + width]
        if len(sample) != width:
            break
        bits.append(sample[0] & 1)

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

    return bytes(result).decode("utf-8", errors="strict")


def attack_try_methods(file_path: str, kind: str, seeds: list,
                       passwords: list, eccs: list) -> list:
    found = []
    if kind == "IMG":
        with tempfile.TemporaryDirectory() as out_dir:
            for key, method in IMAGE_METHODS.items():
                extract = lambda s, p, e, m=method: _extract_image(m, file_path, out_dir, s, p, e)
                for hit in attack_bruteforce_params(extract, seeds, passwords, eccs):
                    hit["method"] = key
                    found.append(hit)
    elif kind == "WAV":
        for key in AUDIO_METHODS:
            extract = lambda s, p, e: _extract_audio(file_path)
            for hit in attack_bruteforce_params(extract, seeds, passwords, eccs):
                hit["method"] = key
                found.append(hit)
    return found


def attack_run(file_path: str, seeds_text: str = "", passwords_text: str = "",
               ecc_text: str = "") -> str:
    if not file_path or not Path(file_path).is_file():
        return "Файл не загружен"

    def split(text, seps):
        for s in seps:
            text = text.replace(s, "\x00")
        return [p.strip() for p in text.split("\x00") if p.strip()]

    seeds = list(DEFAULT_SEEDS)
    for part in split(seeds_text, ", "):
        try:
            n = int(part)
        except ValueError:
            continue
        if n not in seeds:
            seeds.append(n)

    passwords = [None] + split(passwords_text, ",\n")

    eccs = list(DEFAULT_ECC)
    for part in split(ecc_text, ", "):
        try:
            n = int(part)
        except ValueError:
            continue
        if 0 <= n <= 254 and n not in eccs:
            eccs.append(n)

    with open(file_path, "rb") as f:
        header = f.read(12)
    if header.startswith(b"\x89PNG\r\n\x1A\n") or header.startswith(b"BM") \
            or header.startswith((b"II*\x00", b"MM\x00*")) or header.startswith(b"\xFF\xD8\xFF"):
        kind = "IMG"
    elif header.startswith(b"RIFF") and header[8:12] == b"WAVE":
        kind = "WAV"
    else:
        return "Расширение файла не поддерживается, мы работаем только с png, bmp, tiff, jpg, jpeg, wav"

    hits = attack_try_methods(file_path, kind, seeds, passwords, eccs)
    if not hits:
        return "Скрытое сообщение не найдено (файл чистый или неизвестны пароль/seed/параметры)"

    lines = []
    for h in hits:
        pw = f", пароль: {h['password']}" if h["password"] is not None else ""
        ecc = f", ecc: {h['ecc']}" if h["ecc"] is not None else ""
        lines.append(f"[{h['method']}] seed: {h['seed']}{pw}{ecc}\n{h['text']}")
    return "\n\n".join(lines)
