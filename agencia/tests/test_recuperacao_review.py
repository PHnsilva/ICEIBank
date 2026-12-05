import json
import pytest
from agencia.tests.test_transferencias_api import cliente, criar
from agencia.app.services.registro_eventos import RegistroEventos


def test_rollback_preserva_referencias_em_voo(tmp_path, monkeypatch):
    with cliente(tmp_path) as c:
        criar(c, 0)
        estado = c.app.state.estado_agencia
        coord = {"estado": "PREPARANDO", "decisao": None,
                 "participantes": [{"voto": None}]}
        estado.coordenacoes["em-voo"] = coord
        estado.salvar()
        participante = coord["participantes"][0]
        def falhar(*_):
            raise OSError("falha transitória")
        with monkeypatch.context() as m:
            m.setattr("agencia.app.estado_agencia.gravar_atomico", falhar)
            with pytest.raises(OSError):
                c.post("/contas/0/depositar", json={"valor": "1.00"})
        assert estado.coordenacoes["em-voo"] is coord
        assert coord["participantes"][0] is participante
        participante["voto"] = "SIM"
        coord.update(estado="DECIDIDA", decisao="COMMIT")
        estado.salvar()
        salvo = json.loads(estado.caminho.read_text())
        assert salvo["coordenacoes"]["em-voo"]["decisao"] == "COMMIT"


def test_cauda_incompleta_nao_bloqueia_reinicio(tmp_path):
    r = RegistroEventos(0, tmp_path)
    r.registrar("CRIAR_CONTA", [1, 0, 0], {"idConta": 0})
    with r.caminho.open("ab") as f:
        f.write(b'{"tipo": "cortado')
    novo = RegistroEventos(0, tmp_path)
    assert novo.historico(0)[1] == 1
    assert len(list(tmp_path.glob("*.incompleto"))) == 1
    novo.registrar("DEPOSITO", [2, 0, 0], {"idConta": 0})
    assert RegistroEventos(0, tmp_path).historico(0)[1] == 2


def test_corrupcao_intermediaria_nao_e_ocultada(tmp_path):
    r = RegistroEventos(0, tmp_path)
    r.caminho.write_bytes(b'quebrado\n{}\n')
    with pytest.raises(json.JSONDecodeError):
        RegistroEventos(0, tmp_path)
