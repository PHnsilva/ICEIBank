"""Ambiente de teste com três processos reais e persistência isolada."""
from contextlib import contextmanager
from pathlib import Path

from scripts.ambiente_apresentacao import Cluster, ROOT, esperar


class ClusterSprint4(Cluster):
    def __init__(self, dados):
        super().__init__(4, ROOT, Path(dados))
        self.falhas = {}
        self.env.update({
            "TIMEOUT_2PC_SEGUNDOS": "0.7", "REENTREGA_2PC_SEGUNDOS": "3",
            "RESOLUCAO_2PC_SEGUNDOS": "0.7",
        })

    def __enter__(self):
        super().__enter__()
        esperar(lambda: self.lider([0, 1, 2], 2))
        return self

    def iniciar(self, agencia):
        self.env["FALHA_2PC"] = self.falhas.get(agencia, "")
        super().iniciar(agencia)

    def interno(self, metodo, agencia, caminho, corpo=None):
        return self.cliente.request(metodo, f"http://127.0.0.1:{4078+agencia}{caminho}",
            headers={"x-token-interno": self.env["TOKEN_INTERNO"]},
            **({"json": corpo} if corpo is not None else {}))

    def contas(self, ids=(0, 1, 2, 3)):
        return {i: self.cliente.get(f"http://127.0.0.1:{4078+i%3}/contas/{i}").json() for i in ids}

    def transferencia(self, tx_id, valor="10.00"):
        return self.cliente.post("http://127.0.0.1:4079/transferencias", json={
            "idOrigem": 0, "idDestino": 1, "valor": valor, "txId": tx_id,
        })

    def concluida(self, tx_id, decisao):
        r = self.interno("GET", 2, f"/2pc/status/{tx_id}")
        return r.status_code == 200 and r.json().get("estado") == "CONCLUIDA" and r.json()["decisao"] == decisao

    def ler_log(self, agencia):
        return (self.dados / f"eventos-agencia-{agencia}.jsonl").read_text(encoding="utf-8")
