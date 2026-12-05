"""Recuperação da notificação sem incluir a nuvem no caminho do 2PC."""
import asyncio

from agencia.app.main import criar_aplicacao


def test_outbox_reenvia_apos_falha_e_reinicio(tmp_path, monkeypatch):
    monkeypatch.setenv("SNS_TOPIC_ARN", "arn:aws:sns:us-east-1:000000000000:iceibank-transferencias")
    monkeypatch.setenv("AWS_ENDPOINT_URL", "http://localhost:4566")
    app = criar_aplicacao(2, tmp_path)
    estado = app.state.estado_agencia
    estado.coordenacoes["outbox"] = {
        "txId": "outbox", "decisao": "ABORT", "estado": "DECIDIDA",
        "pedido": {"idOrigem": 0, "idDestino": 1, "valor": "2.00"},
        "participantes": [], "publicadoNuvem": False,
    }
    estado.salvar()
    def fora_do_ar(_):
        raise ConnectionError("Emulador indisponível")
    monkeypatch.setattr(app.state.eventos_nuvem, "_publicar", fora_do_ar)
    asyncio.run(app.state.eventos_nuvem.entregar())
    assert not estado.coordenacoes["outbox"]["publicadoNuvem"]

    novo = criar_aplicacao(2, tmp_path)
    publicados = []
    monkeypatch.setattr(novo.state.eventos_nuvem, "_publicar", publicados.append)
    asyncio.run(novo.state.eventos_nuvem.entregar())
    asyncio.run(novo.state.eventos_nuvem.entregar())
    assert len(publicados) == 1
    assert publicados[0]["resultado"] == "ABORT"
    assert criar_aplicacao(2, tmp_path).state.estado_agencia.coordenacoes["outbox"]["publicadoNuvem"]
