"""Regressão do JWT e consumidor RabbitMQ real; não é uma transferência bancária."""
import argparse
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4

import httpx

from agencia.app.auth import emitir_token
from scripts.verificar_docker_sprint4 import EnsaioDocker, ROOT, esperar


def executar(pasta):
    c = EnsaioDocker(pasta)
    try:
        c.login()
        destino = c.ids[2]
        c.ids = [destino]
        r = c.api("POST", 2, "/contas",
            {"id": destino, "nomeAluno": "Teste consumidor legado", "saldoInicial": "100.00"})
        assert r.status_code == 201, r.text
        url = f"http://127.0.0.1:4080/contas/{destino}"
        expirado = emitir_token(c.env["JWT_SECRET"], c.env["LOGIN_USUARIO"], "iceibank-api", -60, tipo="usuario")
        with httpx.Client(trust_env=False, timeout=10) as publico:
            assert publico.get(url).status_code == 401
            assert publico.get(url, headers={"Authorization": "Bearer invalido"}).status_code == 401
            assert publico.get(url, headers={"Authorization": "Bearer " + expirado}).status_code == 401
        assert c.api("GET", 2, f"/contas/{destino}").status_code == 200

        mensagem = {"idConta": destino, "valor": "7.50", "origemAgencia": 0,
            "vetorEnvio": [7, 0, 0], "idTransferencia": "regressao-" + str(uuid4())}
        with httpx.Client(base_url="http://127.0.0.1:15672",
                auth=("iceibank", c.env["RABBITMQ_PASSWORD"]), timeout=10, trust_env=False) as broker:
            fila = "/api/queues/%2F/fila-agencia-2"
            antes = broker.get(fila)
            antes.raise_for_status()
            assert antes.json()["durable"] is True
            assert antes.json()["arguments"]["x-dead-letter-exchange"] == "iceibank.nao-processadas"
            ack_inicial = antes.json().get("message_stats", {}).get("ack", 0)
            for _ in range(2):
                resposta = broker.post("/api/exchanges/%2F/iceibank.eventos/publish", json={
                    "properties": {"delivery_mode": 2, "content_type": "application/json"},
                    "routing_key": "agencia.2.creditar", "payload_encoding": "string",
                    "payload": json.dumps(mensagem)})
                resposta.raise_for_status()
                assert resposta.json()["routed"] is True
            esperar(lambda: broker.get(fila).json().get("message_stats", {}).get("ack", 0) >= ack_inicial + 2)
            final = c.api("GET", 2, f"/contas/{destino}").json()
            assert final["saldo"] == "107.50", final
            eventos = [json.loads(l) for l in c.logs(2).splitlines()]
            creditos = [e for e in eventos if e["tipo"] == "TRANSFERENCIA_CREDITO_REMOTO"
                and e["detalhes"].get("idTransferencia") == mensagem["idTransferencia"]]
            assert len(creditos) == 1
            c.mostrar("continuidade-jwt-rabbitmq", {
                "jwtSemToken": 401, "jwtInvalido": 401, "jwtExpirado": 401, "jwtValido": 200,
                "mensagensEntregues": 2, "creditosAplicados": 1, "conta": final,
                "observacao": "Teste isolado do consumidor legado; as transferências públicas continuam no 2PC."})
        return c.resultados
    finally:
        c.salvar_logs()
        c.http.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dados", type=Path, default=ROOT / ".local/sprint4" / ("mensageria-" + time.strftime("%Y%m%d-%H%M%S")))
    executar(p.parse_args().dados)


if __name__ == "__main__":
    main()
