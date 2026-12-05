
import inspect
import itertools
import tempfile
from pathlib import Path
from typing import Callable, Optional

from imagestego import lsb_extract_message
from imagestego.stego_tools import run_stego_batch
from imagestego.steganography.audio_lsb import extract_message as audio_lsb_extract_message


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


def attack_bruteforce_params(extract: Callable, seeds: list, passwords: list, eccs: list, stop_on_first: bool = True) -> list:
    results = []

    for seed, password, ecc in itertools.product(seeds, passwords, eccs):
        try:
            message = extract(seed, password, ecc)
        except Exception:
            continue

        if isinstance(message, str) and message:
            results.append({
                "seed": seed,
                "password": password,
                "ecc": ecc,
                "text": message
            })

            if stop_on_first:
                break

    return results

def _extract_image(method: str, file_path: str, out_dir: str, seed, password, ecc) -> Optional[str]:
    if method == "lsb":
        parameters = inspect.signature(lsb_extract_message).parameters
        kwargs = {}

        if password is not None and "password" in parameters:
            kwargs["password"] = password

        if seed is not None and "seed" in parameters:
            kwargs["seed"] = seed

        if ecc is not None and "ecc_nsym" in parameters:
            kwargs["ecc_nsym"] = ecc

        return lsb_extract_message(file_path, **kwargs)["message"]

    settings = {"seed": seed}

    if ecc is not None:
        settings["ecc_nsym"] = ecc

    rows = run_stego_batch(
        [{"name": Path(file_path).name, "path": file_path}],
        out_dir,
        method=method,
        operation="extract",
        settings=settings,
        password=password
    )

    if not rows:
        return None

    result = rows[0]

    if isinstance(result, str):
        import ast
        result = ast.literal_eval(result)

    if not result.get("ok", True) or "message" not in result:
        return None

    return result["message"]

def _extract_audio(file_path: str, seed, password, ecc) -> Optional[str]:
    parameters = inspect.signature(audio_lsb_extract_message).parameters
    kwargs = {}

    if password is not None and "password" in parameters:
        kwargs["password"] = password

    if seed is not None and "seed" in parameters:
        kwargs["seed"] = seed

    if ecc is not None and "ecc_nsym" in parameters:
        kwargs["ecc_nsym"] = ecc

    result = audio_lsb_extract_message(file_path, **kwargs)

    if isinstance(result, dict):
        result = result.get("message")

    return result

def attack_try_methods(file_path: str, kind: str, seeds: list, passwords: list, eccs: list) -> list:
    found = []

    if kind == "IMG":
        with tempfile.TemporaryDirectory() as out_dir:
            for key, method in IMAGE_METHODS.items():
                extract = lambda s, p, e, m=method: _extract_image(m, file_path, out_dir, s, p, e)

                for item in attack_bruteforce_params(extract, seeds, passwords, eccs):
                    item["method"] = key
                    found.append(item)

    elif kind == "WAV":
        for key in AUDIO_METHODS:
            extract = lambda s, p, e: _extract_audio(file_path, s, p, e)

            for item in attack_bruteforce_params(extract, seeds, passwords, eccs):
                item["method"] = key
                found.append(item)

    return found

