import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import uuid

import aio_pika

from agencia.app.services.relogio_vetorial import comparar_vetores
from scripts.ambiente_sprint2 import aguardar


def test_topologia_duravel_e_credito_vetorial(agencias, contas):
    ambiente = agencias["ambiente"]
    id, _ = contas
    if ambiente._gerencia is not None:
        filas = {fila["name"]: fila for fila in ambiente.filas()}
        for i in range(3):
            assert filas[f"fila-agencia-{i}"]["durable"] is True
            assert filas[f"fila-agencia-{i}"]["arguments"]["x-dead-letter-exchange"] == "iceibank.nao-processadas"
            assert filas[f"fila-agencia-{i}.nao-processadas"]["durable"] is True
        exchanges = ambiente._gerencia.get("/api/exchanges/" + ambiente.vhost).json()
        principal = next(e for e in exchanges if e["name"] == "iceibank.eventos")
        assert principal["type"] == "topic" and principal["durable"] is True
        bindings = ambiente._gerencia.get("/api/bindings/" + ambiente.vhost).json()
        for i in range(3):
            assert any(b["source"] == "iceibank.eventos" and b["destination"] == f"fila-agencia-{i}"
                       and b["routing_key"] == f"agencia.{i}.creditar" for b in bindings)

    mensagem = publicar(ambiente, id+1, "7.50")
    aguardar(lambda: ambiente.saldo(id+1) == "107.50")
    h = ambiente.cliente.get(f"http://localhost:4079/contas/{id+1}/historico").json()
    recebido = h["eventos"][-1]
    assert recebido["tipo"] == "TRANSFERENCIA_CREDITO_REMOTO"
    assert recebido["detalhes"]["idTransferencia"] == mensagem["idTransferencia"]
    assert comparar_vetores(mensagem["vetorEnvio"], recebido["timestampVetorial"]) == "ANTES"


def publicar(ambiente, destino, valor, id_transferencia=None):
    mensagem = {"idConta": destino, "valor": valor, "origemAgencia": 0,
                "vetorEnvio": [7, 0, 0], "idTransferencia": id_transferencia or str(uuid.uuid4())}

    async def enviar():
        conexao = await aio_pika.connect_robust(ambiente.url)
        try:
            canal = await conexao.channel(publisher_confirms=True)
            exchange = await canal.get_exchange("iceibank.eventos")
            await exchange.publish(aio_pika.Message(
                body=json.dumps(mensagem).encode(),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            ), routing_key=f"agencia.{destino % 3}.creditar")
        finally:
            await conexao.close()
    with ThreadPoolExecutor(max_workers=1) as executor:
        executor.submit(lambda: asyncio.run(enviar())).result()
    return mensagem


def test_compatibilidade_amqp_retorno_e_dlq(agencias, contas):
    ambiente = agencias["ambiente"]
    id, _ = contas
    ambiente.parar(1)
    mensagem = publicar(ambiente, id+1, "8.00")
    ambiente.iniciar(1)
    aguardar(lambda: ambiente.saldo(id+1) == "108.00")
    # Reentrega do mesmo credito e idempotente mesmo depois do reinicio.
    publicar(ambiente, id+1, "8.00", mensagem["idTransferencia"])
    assert ambiente.saldo(id+1) == "108.00"
    ausente = publicar(ambiente, id+3001, "5.00")
    if ambiente._gerencia is not None:
        mensagens = aguardar(lambda: [
            m for m in ambiente.mensagem_dlq(1)
            if json.loads(m["payload"])["idTransferencia"] == ausente["idTransferencia"]
        ])
        assert mensagens[0]["properties"]["headers"]["x-death"][0]["reason"] == "rejected"
    assert ambiente.saldo(id+1) == "108.00"
