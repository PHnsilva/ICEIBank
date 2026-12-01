from fastapi.testclient import TestClient

from agencia.app.services.creditos import processar_credito
from agencia.app.main import criar_aplicacao


from agencia.tests.test_transferencias_api import cliente


def criar(c, id):
    assert c.post("/contas", json={"id": id, "nomeAluno": "Aluno", "saldoInicial": "100.00"}).status_code == 201


def test_historico_isola_contas_e_ordena_operacoes(tmp_path):
    with cliente(tmp_path) as c:
        criar(c, 0)
        criar(c, 3)
        c.post("/contas/0/depositar", json={"valor": "10.00"})
        c.post("/contas/0/sacar", json={"valor": "5.00"})
        c.post("/transferencias", json={"idOrigem": 0, "idDestino": 3, "valor": "20.00"})
        h = c.get("/contas/0/historico").json()
        assert h["saldoAtual"] == "85.00"
        assert [e["tipo"] for e in h["eventos"]] == ["CRIAR_CONTA", "DEPOSITO", "SAQUE", "2PC_COMMIT_APLICADO"]
        assert all(len(e["timestampVetorial"]) == 3 for e in h["eventos"])
        h = c.get("/contas/3/historico").json()
        assert h["saldoAtual"] == "120.00"
        assert [e["tipo"] for e in h["eventos"]] == ["CRIAR_CONTA", "2PC_COMMIT_APLICADO"]
        pag = c.get("/contas/0/historico?offset=1&limite=2").json()
        assert pag["total"] == 4
        assert [e["tipo"] for e in pag["eventos"]] == ["DEPOSITO", "SAQUE"]
        assert c.get("/contas/0/historico?offset=99").json()["eventos"] == []
        for query in ("limite=0", "limite=101", "offset=-1"):
            assert c.get("/contas/0/historico?"+query).status_code == 422
        assert c.get("/contas/999/historico").status_code == 404
        assert c.get("/contas/0/historico", headers={"Authorization": ""}).status_code == 401


def test_historico_falha_remota_nao_simula_compensacao(tmp_path):
    with cliente(tmp_path) as c:
        c.app.state.mensageria.falhar = True
        criar(c, 0)
        assert c.post("/transferencias", json={"idOrigem": 0, "idDestino": 1, "valor": "5.00"}).status_code == 422
        h = c.get("/contas/0/historico").json()
        assert h["saldoAtual"] == "100.00"
        assert [e["tipo"] for e in h["eventos"]] == ["CRIAR_CONTA", "2PC_ABORT_APLICADO"]


def test_historico_credito_remoto_e_reinicio(tmp_path):
    with cliente(tmp_path, agencia=1) as c:
        criar(c, 1)
        corpo = {"idConta": 1, "valor": "2.50", "vetorEnvio": [4, 0, 0], "origemAgencia": 0}
        assert c.portal.call(processar_credito, c.app.state.estado_agencia, corpo) is True
        h = c.get("/contas/1/historico").json()
        assert h["eventos"][-1]["tipo"] == "TRANSFERENCIA_CREDITO_REMOTO"
        assert h["eventos"][-1]["timestampVetorial"] == [4, 2, 0]
        assert h["saldoAtual"] == "102.50"
    with cliente(tmp_path, agencia=1) as novo:
        assert novo.get("/contas/1").json()["saldo"] == "102.50"
        assert novo.get("/contas/1/historico").json()["total"] == 2


def test_saque_rejeitado_nao_cria_evento(tmp_path):
    with cliente(tmp_path) as c:
        criar(c, 0)
        assert c.post("/contas/0/sacar", json={"valor": "101.00"}).status_code == 422
        assert c.get("/contas/0/historico").json()["total"] == 1


def test_destino_local_ausente_historico_reconcilia_saldo(tmp_path):
    with cliente(tmp_path) as c:
        criar(c, 0)
        assert c.post("/transferencias", json={"idOrigem": 0, "idDestino": 3, "valor": "10.00"}).status_code == 422
        h = c.get("/contas/0/historico").json()
        assert h["saldoAtual"] == "100.00"
        assert [e["tipo"] for e in h["eventos"]] == ["CRIAR_CONTA", "2PC_ABORT_APLICADO"]
        assert c.get("/contas/0").json()["reservado"] == "0.00"
