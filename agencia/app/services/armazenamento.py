"""Snapshots JSON duráveis. Um único processo escreve cada volume."""
import json
import os
import tempfile
from pathlib import Path


def gravar_atomico(caminho: Path, dados: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    descritor, temporario = tempfile.mkstemp(prefix=caminho.name + "-", suffix=".tmp", dir=caminho.parent)
    try:
        with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, allow_nan=False)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.replace(temporario, caminho)
        if os.name != "nt":
            pasta = os.open(caminho.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(pasta)
            finally:
                os.close(pasta)
    finally:
        Path(temporario).unlink(missing_ok=True)
