import asyncio
from decimal import Decimal
import os

import httpx
import pytest
from fastapi.testclient import TestClient

from agencia.app.main import criar_aplicacao
from agencia.app.protocolo_schemas import Preparar
from agencia.app.services.creditos import processar_credito


def cliente(tmp_path, agencia=0):
    app = criar_aplicacao(agencia, tmp_path)
    app.state.eleicao.lider = agencia

    async def enviar(par, caminho, corpo=None, timeout=None):
        if par != agencia:
            raise httpx.ConnectError("Participante indisponível no teste isolado.")
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://teste",
                headers={"x-token-interno": app.state.token_interno}) as http:
            r = await http.request("GET" if corpo is None else "POST", caminho, json=corpo)
            r.raise_for_status()
            return r.json()
    app.state.cliente_interno.enviar = enviar
    c = TestClient(app)
    token = c.post("/auth/login", json={"usuario": "aluno", "senha": "senha-teste"}).json()["access_token"]
    c.headers["Authorization"] = "Bearer " + token
    return c


def criar(c, id, saldo="100.00"):
    assert c.post("/contas", json={"id": id, "nomeAluno": "Aluno", "saldoInicial": saldo}).status_code == 201


def test_local_2pc_credita_duas_contas_e_persiste_idempotencia(tmp_path):
    pedido = {"idOrigem": 0, "idDestino": 3, "valor": "10.00", "txId": "transferencia-teste"}
    with cliente(tmp_path) as c:
        criar(c, 0)
        criar(c, 3, "50.00")
        r = c.post("/transferencias", json=pedido)
        assert r.status_code == 200
        assert r.json()["resultado"] == "COMMIT"
        assert r.json()["status"] == "concluida"
        assert c.get("/contas/0").json()["saldo"] == "90.00"
        assert c.get("/contas/3").json()["saldo"] == "60.00"
        assert c.post("/transferencias", json=pedido).json() == r.json()
        assert c.post("/transferencias", json={**pedido, "valor": "11.00"}).status_code == 409
        assert not c.app.state.mensageria.publicadas
    with cliente(tmp_path) as c:
        assert c.post("/transferencias", json=pedido).json()["resultado"] == "COMMIT"
        assert c.get("/contas/0").json()["saldo"] == "90.00"
        assert c.get("/contas/0").json()["reservado"] == "0.00"


def test_destino_indisponivel_aborta_sem_debito(tmp_path):
    with cliente(tmp_path) as c:
        criar(c, 0)
        r = c.post("/transferencias", json={"idOrigem": 0, "idDestino": 1, "valor": "30.00"})
        assert r.status_code == 422
        assert r.json()["resultado"] == "ABORT"
        assert c.get("/contas/0").json()["saldo"] == "100.00"
        assert c.get("/contas/0").json()["reservado"] == "0.00"
        assert not c.app.state.mensageria.publicadas


def test_transferencia_para_propria_conta_e_rejeitada(tmp_path):
    with cliente(tmp_path) as c:
        criar(c, 0)
        r = c.post("/transferencias", json={"idOrigem": 0, "idDestino": 0, "valor": "10.00"})
        assert r.status_code == 400
        assert c.get("/contas/0").json()["saldo"] == "100.00"


def test_reserva_duravel_impede_gasto_e_decisoes_contraditorias(tmp_path):
    with cliente(tmp_path) as c:
        criar(c, 0)
        preparar = {"txId": "reserva", "coordenador": 2,
                    "operacao": {"tipo": "DEBITO", "idConta": 0, "valor": "80.00"}}
        headers = {"x-token-interno": c.app.state.token_interno}
        assert c.post("/2pc/preparar", json=preparar).status_code == 401
        for _ in range(2):
            assert c.post("/2pc/preparar", json=preparar, headers=headers).json()["voto"] == "SIM"
        assert c.get("/contas/0").json()["reservado"] == "80.00"
        assert c.post("/contas/0/sacar", json={"valor": "30.00"}).status_code == 422
        assert c.post("/2pc/preparar", json={**preparar, "txId": "concorrente"}, headers=headers).json()["voto"] == "NAO"
    with cliente(tmp_path) as c:
        headers = {"x-token-interno": c.app.state.token_interno}
        assert c.get("/contas/0").json()["reservado"] == "80.00"
        decisao = {"txId": "reserva", "decisao": "COMMIT"}
        for _ in range(2):
            assert c.post("/2pc/decidir", json=decisao, headers=headers).status_code == 200
        assert c.get("/contas/0").json()["saldo"] == "20.00"
        assert c.get("/contas/0").json()["reservado"] == "0.00"
        assert c.post("/2pc/decidir", json={**decisao, "decisao": "ABORT"}, headers=headers).status_code == 409


def test_abort_adiantado_rejeita_preparar_atrasado(tmp_path):
    with cliente(tmp_path) as c:
        criar(c, 0)
        headers = {"x-token-interno": c.app.state.token_interno}
        assert c.post("/2pc/decidir", headers=headers, json={"txId": "atrasada", "decisao": "ABORT"}).status_code == 200
        r = c.post("/2pc/preparar", headers=headers, json={
            "txId": "atrasada", "coordenador": 2, "operacao": {"tipo": "DEBITO", "idConta": 0, "valor": "90.00"},
        })
        assert r.json()["voto"] == "NAO"
        assert c.get("/contas/0").json()["disponivel"] == "100.00"


def test_falha_na_gravacao_restaura_estado_confirmado(tmp_path, monkeypatch):
    with cliente(tmp_path) as c:
        criar(c, 0)
        def indisponivel(*_):
            raise OSError("Disco indisponível")
        monkeypatch.setattr("agencia.app.estado_agencia.gravar_atomico", indisponivel)
        with pytest.raises(OSError):
            c.post("/contas/0/depositar", json={"valor": "1.00"})
        assert c.get("/contas/0").json()["saldo"] == "100.00"
        assert c.get("/contas/0/historico").json()["total"] == 1


def test_nova_lider_nao_aborta_promessa_da_coordenadora_original(tmp_path):
    with cliente(tmp_path) as c:
        criar(c, 0)
        headers = {"x-token-interno": c.app.state.token_interno}
        assert c.post("/2pc/preparar", headers=headers, json={
            "txId": "lider-antiga", "coordenador": 2,
            "operacao": {"tipo": "DEBITO", "idConta": 0, "valor": "10.00"},
        }).json()["voto"] == "SIM"
        r = c.post("/2pc/decidir", headers=headers, json={
            "txId": "lider-antiga", "decisao": "ABORT", "coordenador": 1,
        })
        assert r.status_code == 409
        assert c.get("/contas/0").json()["reservado"] == "10.00"
        assert c.post("/2pc/decidir", headers=headers, json={
            "txId": "lider-antiga", "decisao": "COMMIT", "coordenador": 2,
        }).status_code == 200
        assert c.get("/contas/0").json()["saldo"] == "90.00"
        assert c.get("/contas/0").json()["reservado"] == "0.00"


def test_consumidor_combina_vetor_e_credita(tmp_path):
    with cliente(tmp_path, 1) as c:
        criar(c, 1)
        assert c.portal.call(processar_credito, c.app.state.estado_agencia,
            {"idConta": 1, "valor": "30.00", "origemAgencia": 0, "vetorEnvio": [3, 0, 0]})
        assert c.get("/contas/1").json()["saldo"] == "130.00"
        assert c.app.state.estado_agencia.relogio.valor == [3, 2, 0]


def test_conta_ausente_rejeita_mas_registra_recebimento(tmp_path):
    with cliente(tmp_path, 1) as c:
        assert c.portal.call(processar_credito, c.app.state.estado_agencia,
            {"idConta": 1, "valor": "30.00", "origemAgencia": 0, "vetorEnvio": [3, 0, 0]}) is False
        assert c.app.state.estado_agencia.relogio.valor == [3, 1, 0]
        assert "CREDITO_REMOTO_FALHOU" in (tmp_path / "eventos-agencia-1.jsonl").read_text()


@pytest.mark.parametrize("alteracoes", [
    {"vetorEnvio": [1, 2]}, {"vetorEnvio": [True, 0, 0]}, {"valor": "-1.00"},
    {"valor": "1.001"}, {"idConta": 0}, {"origemAgencia": 1}, {"idOrigem": 2},
])
def test_mensagem_invalida_nao_credita(tmp_path, alteracoes):
    with cliente(tmp_path, 1) as c:
        criar(c, 1)
        corpo = {"idConta": 1, "valor": "30.00", "origemAgencia": 0, "vetorEnvio": [3, 0, 0]}
        assert c.portal.call(processar_credito, c.app.state.estado_agencia, {**corpo, **alteracoes}) is False
        assert c.get("/contas/1").json()["saldo"] == "100.00"
        assert c.app.state.estado_agencia.relogio.valor == [0, 2, 0]
