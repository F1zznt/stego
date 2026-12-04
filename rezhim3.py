#реализация режима 3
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
    for current_seed, current_password, current_ecc in itertools.product(seeds, passwords, eccs):
        try:
            message = extract(current_seed, current_password, current_ecc)
        except Exception:
            continue
        if isinstance(message, str) and message:
            results.append({"seed": current_seed, "password": current_password, "ecc": current_ecc, "text": message})
            if stop_on_first:
                break
    return results