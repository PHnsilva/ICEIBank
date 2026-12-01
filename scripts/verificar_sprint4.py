"""Reproduz cinco cenários com quedas reais de processos, sem Docker."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
from pathlib import Path
import time

from scripts.ambiente_apresentacao import ROOT, esperar
from scripts.ambiente_sprint4 import ClusterSprint4


def invariante(cluster, total):
    contas = cluster.contas()
    assert sum(Decimal(c["saldo"]) for c in contas.values()) == total, contas
    assert all(Decimal(c["reservado"]) == 0 for c in contas.values()), contas
    return contas


def executar(pasta, observador=None):
    if pasta.exists() and any(pasta.iterdir()):
        raise ValueError("Escolha uma pasta nova para não alterar um ensaio anterior.")
    resultados = []
    mostrar = observador or (lambda *_: None)
    with ClusterSprint4(pasta) as c:
        for id in (0, 1, 2, 3):
            c.criar(id)
        total = Decimal("400")
        r = c.transferencia("commit")
        assert r.status_code == 200 and r.json()["resultado"] == "COMMIT", r.text
        assert c.saldo(0) == "90.00" and c.saldo(1) == "110.00"
        assert c.transferencia("commit").json()["resultado"] == "COMMIT"
        invariante(c, total)
        mostrar("2pc-commit", c, r.json())
        c.parar(0)
        c.iniciar(0)
        assert c.saldo(0) == "90.00"
        mostrar("persistencia-processo", c, c.contas())
        for rota in ("/2pc/transacoes", "/2pc/status/commit"):
            assert c.cliente.get("http://127.0.0.1:4078" + rota).status_code == 401
        mostrar("token-interno-401", c, {"semToken": 401, "comToken": c.interno("GET", 0, "/2pc/transacoes").status_code})
        r = c.transferencia("insuficiente", "999.00")
        assert r.status_code == 422 and r.json()["resultado"] == "ABORT"
        invariante(c, total)
        mostrar("2pc-abort", c, r.json())

        c.parar(1)
        r = c.cliente.post("http://127.0.0.1:4078/transferencias",
            json={"idOrigem": 0, "idDestino": 1, "valor": "10.00", "txId": "cenario-1"})
        assert r.status_code == 422, r.text
        c.iniciar(1)
        esperar(lambda: c.concluida("cenario-1", "ABORT"))
        mostrar("participante-fora-do-ar", c, {"resultado": r.json(), "aposRetorno": c.contas()})
        resultados.append({"cenario": 1, "http": r.status_code, "resultado": "ABORT",
                           "contas": invariante(c, total)})

        for numero, agencia, ponto, decisao in (
            (2, 0, "participante-apos-votar", "ABORT"),
            (3, 2, "coordenador-antes-de-decidir", "ABORT"),
            (4, 2, "coordenador-apos-decidir", "COMMIT"),
        ):
            esperar(lambda: c.lider([0, 1, 2], 2))
            c.parar(agencia)
            c.falhas[agencia] = ponto
            c.iniciar(agencia)
            esperar(lambda: c.lider([0, 1, 2], 2))
            r = c.transferencia(f"cenario-{numero}")
            esperar(lambda: c.processos[agencia].poll() is not None)
            c.iniciar(agencia)
            esperar(lambda: c.concluida(f"cenario-{numero}", decisao))
            resultados.append({"cenario": numero, "ponto": ponto, "http": r.status_code,
                               "resultado": decisao, "contas": invariante(c, total)})
            mostrar({2: "falha-participante", 3: "falha-coordenador", 4: "commit-apos-queda"}[numero], c, resultados[-1])
            print(f"Cenário {numero} confirmado: {decisao}", flush=True)

        esperar(lambda: c.lider([0, 1, 2], 2))
        c.parar(2)
        marcador = c.dados / "falha-2-coordenador-antes-de-decidir.consumida"
        marcador.unlink(missing_ok=True)  # Apenas o marcador deste ensaio descartável.
        c.falhas[2] = "coordenador-antes-de-decidir"
        c.iniciar(2)
        esperar(lambda: c.lider([0, 1, 2], 2))
        r = c.transferencia("cenario-5", "50.00")
        esperar(lambda: c.processos[2].poll() is not None)
        esperar(lambda: "2PC_BLOQUEADA_AGUARDANDO_COORDENADOR" in c.ler_log(0))
        bloqueada = c.cliente.get("http://127.0.0.1:4078/contas/0").json()
        assert Decimal(bloqueada["reservado"]) == Decimal("50")
        saque = c.cliente.post("http://127.0.0.1:4078/contas/0/sacar", json={"valor": bloqueada["saldo"]})
        assert saque.status_code == 422
        mostrar("bloqueio", c, {"conta": bloqueada, "saque": saque.json(), "http": saque.status_code})
        c.iniciar(2)
        esperar(lambda: c.concluida("cenario-5", "ABORT"))
        resultados.append({"cenario": 5, "http": r.status_code, "saqueBloqueado": saque.status_code,
                           "duranteBloqueio": bloqueada, "contas": invariante(c, total)})

        # Queda adicional exigida pelo contrato, durante a entrega da decisão.
        esperar(lambda: c.lider([0, 1, 2], 2))
        c.parar(0)
        c.falhas[0] = "participante-antes-de-aplicar"
        c.iniciar(0)
        r = c.transferencia("antes-de-aplicar")
        assert r.json()["resultado"] == "COMMIT"
        esperar(lambda: c.processos[0].poll() is not None)
        c.iniciar(0)
        esperar(lambda: c.concluida("antes-de-aplicar", "COMMIT"))
        invariante(c, total)
        # Concorrência real: dois pedidos disputam os mesmos fundos.
        esperar(lambda: c.lider([0, 1, 2], 2))
        with ThreadPoolExecutor(max_workers=2) as executor:
            respostas = list(executor.map(lambda tx: c.transferencia(tx, "60.00"), ["concorrente-a", "concorrente-b"]))
        assert sorted(r.status_code for r in respostas) == [200, 422]
        invariante(c, total)

        # Nuvem inacessível não impede o protocolo.
        c.parar(2)
        c.env["SNS_TOPIC_ARN"] = "arn:aws:sns:us-east-1:000000000000:iceibank-transferencias"
        c.env["AWS_ENDPOINT_URL"] = "http://127.0.0.1:4566"
        c.falhas[2] = ""
        c.iniciar(2)
        esperar(lambda: c.lider([0, 1, 2], 2))
        c.env["SNS_TOPIC_ARN"] = ""
        r = c.transferencia("nuvem-indisponivel", "1.00")
        assert r.status_code == 200 and r.json()["resultado"] == "COMMIT", r.text
        esperar(lambda: "NUVEM_PUBLICACAO_FALHOU" in c.ler_log(2))
        resultados.append({"cenario": "nuvem-indisponivel", "http": r.status_code,
                           "contas": invariante(c, total)})
        mostrar("nuvem-fora-do-ar", c, resultados[-1])
        mostrar("transacoes-js", c, c.interno("GET", 2, "/2pc/transacoes").json())
        assert "2PC_ABORTO_PRESUMIDO" in c.ler_log(2)
        assert "2PC_RESOLVIDA_POR_CONSULTA" in c.ler_log(0) + c.ler_log(1)
    (pasta / "cenarios.json").write_text(json.dumps(resultados, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Ensaios nativos aprovados. Registros em {pasta}", flush=True)
    return resultados


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dados", type=Path, default=ROOT / ".local/sprint4" / time.strftime("%Y%m%d-%H%M%S"))
    args = parser.parse_args()
    executar(args.dados.resolve())


if __name__ == "__main__":
    main()
