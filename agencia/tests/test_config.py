"""Testes da configuração e do particionamento de contas."""

import pytest

from agencia.app.config import (
    agencia_responsavel,
    validar_agencia_id,
)


@pytest.mark.parametrize("base,publica,hosts", [
    (None, None, None),
    ("4000", "4078", "agencia-0,agencia-1,agencia-2"),
])
def test_configuracao_nativa_e_docker(monkeypatch, base, publica, hosts):
    from importlib.util import spec_from_file_location, module_from_spec
    from pathlib import Path
    for chave, valor in (("PORTA_BASE", base), ("PORTA_PUBLICA_BASE", publica),
                         ("AGENCIAS_HOSTS", hosts)):
        if valor is None:
            monkeypatch.delenv(chave, raising=False)
        else:
            monkeypatch.setenv(chave, valor)
    spec = spec_from_file_location("config_isolada", Path(__file__).parents[1] / "app/config.py")
    config = module_from_spec(spec)
    spec.loader.exec_module(config)
    assert config.OFFSET == 78 and config.NUMERO_AGENCIAS == 3
    assert config.PORTA_BASE == (4000 if base else 4078)
    assert config.PORTAS_AGENCIAS == ((4000, 4001, 4002) if base else (4078, 4079, 4080))
    assert config.URLS_AGENCIAS == tuple(f"http://localhost:{4078+i}" for i in range(3))
    assert config.porta_da_agencia(2) == (4002 if base else 4080)
    assert config.url_da_agencia(1) == "http://localhost:4079"
    assert config.url_interna(2) == ("http://agencia-2:4002" if base else "http://127.0.0.1:4080")


@pytest.mark.parametrize(
    ("id_conta", "agencia_esperada"),
    [(0, 0), (1, 1), (2, 2), (3, 0), (10, 1)],
)
def test_particionamento_de_contas(id_conta: int, agencia_esperada: int) -> None:
    assert agencia_responsavel(id_conta) == agencia_esperada


@pytest.mark.parametrize("agencia_id", [-1, 3, 100])
def test_rejeita_identificador_de_agencia_invalido(agencia_id: int) -> None:
    with pytest.raises(ValueError, match="AGENCIA_ID deve estar entre 0 e 2"):
        validar_agencia_id(agencia_id)
