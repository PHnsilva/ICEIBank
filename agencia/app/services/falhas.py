"""Pontos de queda que disparam uma vez por volume e configuração."""
import os
from pathlib import Path

from .armazenamento import gravar_atomico

PONTOS = {
    "participante-apos-votar", "participante-antes-de-aplicar",
    "coordenador-antes-de-decidir", "coordenador-apos-decidir",
}


def falhar(estado, ponto: str):
    if os.environ.get("FALHA_2PC") != ponto:
        return
    marcador = estado.caminho.with_name(f"falha-{estado.agencia_id}-{ponto}.consumida")
    if marcador.exists():
        return
    gravar_atomico(marcador, {"ponto": ponto, "agencia": estado.agencia_id})
    print(f"[FALHA INJETADA] {ponto}", flush=True)
    os._exit(1)
