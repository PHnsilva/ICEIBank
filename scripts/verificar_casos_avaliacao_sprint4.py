"""Casos do roteiro: destino ausente, líder participante e comprovante ABORT."""
import argparse

from scripts.verificar_docker_sprint4 import EnsaioDocker, esperar
from scripts.verificar_nuvem_sprint4 import comprovante, sdk


def executar(pasta):
    c = EnsaioDocker(pasta)
    s3, dynamo, gateway = [sdk(s) for s in ("s3", "dynamodb", "apigateway")]
    try:
        esperar(c.lider)
        c.login()
        for id_conta in c.ids:
            resposta = c.api("POST", id_conta % 3, "/contas", {
                "id": id_conta, "nomeAluno": "Auditoria Sprint 4", "saldoInicial": "100.00"})
            assert resposta.status_code == 201, resposta.text
        destino_ausente = 99999998
        assert c.api("GET", destino_ausente % 3, f"/contas/{destino_ausente}").status_code == 404
        casos = (
            ("destino-ausente", destino_ausente, 422, "ABORT"),
            ("lider-participante", c.ids[2], 200, "COMMIT"),
        )
        api = next(a for a in gateway.get_rest_apis()["items"] if a["name"] == "iceibank-comprovantes")
        url = f"http://127.0.0.1:4566/_aws/execute-api/{api['id']}/local/comprovantes/"
        for nome, destino, http, resultado in casos:
            tx_id = c.prefixo + "-" + nome
            resposta = c.api("POST", 1, "/transferencias", {
                "txId": tx_id, "idOrigem": c.ids[0], "idDestino": destino, "valor": "1.00"})
            assert resposta.status_code == http, resposta.text
            assert resposta.json()["resultado"] == resultado
            esperar(lambda: c.concluida(nome, resultado))
            contas = c.invariante()
            assert contas[c.ids[0]]["saldo"] == ("100.00" if resultado == "ABORT" else "99.00")
            if resultado == "COMMIT":
                assert contas[c.ids[2]]["saldo"] == "101.00"
                estado = c.api("GET", 2, "/2pc/transacoes", interno=True).json()
                assert any(t["txId"] == tx_id for t in estado["coordenacoes"])
                assert any(t["txId"] == tx_id for t in estado["participacoes"])
            prova = esperar(lambda: comprovante(s3, dynamo, tx_id), timeout=180)
            assert prova["evento"]["resultado"] == resultado
            consulta = c.http.get(url + tx_id)
            assert consulta.status_code == 200 and consulta.json() == prova["evento"], consulta.text
            c.mostrar(nome, {"http": http, "resposta": resposta.json(), "contas": contas,
                            "comprovante": prova, "apiHttp": consulta.status_code})
        return c.resultados
    finally:
        c.salvar_logs()
        c.http.close()
        for cliente in (s3, dynamo, gateway):
            cliente.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dados", required=True)
    executar(parser.parse_args().dados)
