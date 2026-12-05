"""Valida SNS/SQS/Lambda/S3/DynamoDB/API e recuperação da outbox no LocalStack."""
import argparse
import json
from pathlib import Path
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from dotenv import set_key

from scripts.verificar_docker_sprint4 import EnsaioDocker, ROOT, esperar

TOPICO = "arn:aws:sns:us-east-1:000000000000:iceibank-transferencias"
BUCKET = TABELA = "iceibank-comprovantes"


def sdk(servico):
    return boto3.client(servico, endpoint_url="http://127.0.0.1:4566", region_name="us-east-1",
        aws_access_key_id="test", aws_secret_access_key="test",
        config=Config(connect_timeout=2, read_timeout=45, retries={"max_attempts": 1}))


def comprovante(s3, dynamo, tx_id):
    try:
        objeto = s3.get_object(Bucket=BUCKET, Key=f"comprovantes/{tx_id}.json")
        with objeto["Body"] as corpo:
            evento = json.loads(corpo.read())
        item = dynamo.get_item(TableName=TABELA, Key={"txId": {"S": tx_id}}, ConsistentRead=True).get("Item")
        if not item:
            return None
        return {"evento": evento, "indice": item, "etag": objeto["ETag"],
                "alteradoEm": objeto["LastModified"].isoformat()}
    except ClientError as erro:
        if erro.response["Error"]["Code"] in ("NoSuchKey", "404", "ResourceNotFoundException", "NoSuchBucket"):
            return None
        raise


def executar(pasta, observador=None):
    c = EnsaioDocker(pasta, observador)
    clientes = []
    try:
        if not c.env.get("LOCALSTACK_AUTH_TOKEN"):
            raise RuntimeError("Configure o token Hobby no .env local antes deste ensaio.")
        c.compose("--profile", "nuvem", "up", "-d", "localstack")
        esperar(lambda: c.http.get("http://127.0.0.1:4566/_localstack/health").status_code == 200)
        provisionamento = c.compose("--profile", "nuvem", "exec", "-T", "localstack", "sh", "/scripts/init.sh")
        assert "SNS_TOPIC_ARN=" + TOPICO in provisionamento
        set_key(str(ROOT / ".env"), "SNS_TOPIC_ARN", TOPICO)
        c.env["SNS_TOPIC_ARN"] = TOPICO
        c.compose("up", "-d", "--no-deps", "--force-recreate", "agencia-0", "agencia-1", "agencia-2")
        esperar(c.lider)
        c.login()
        for id in c.ids:
            r = c.api("POST", id % 3, "/contas",
                {"id": id, "nomeAluno": "Demonstração nuvem Sprint 4", "saldoInicial": "100.00"})
            assert r.status_code == 201, r.text
        saude = c.http.get("http://127.0.0.1:4566/_localstack/health").json()
        c.mostrar("localstack-saude", {"servicos": {
            k: saude["services"][k] for k in ("sns", "sqs", "lambda", "s3", "dynamodb", "apigateway")},
            "docker": c.compose("--profile", "nuvem", "ps", "localstack")})

        s3, dynamo, lamb, gateway = [sdk(s) for s in ("s3", "dynamodb", "lambda", "apigateway")]
        clientes += [s3, dynamo, lamb, gateway]
        r = c.transferir("nuvem-commit")
        assert r.status_code == 200 and r.json()["resultado"] == "COMMIT", r.text
        tx_id = r.json()["txId"]
        prova = esperar(lambda: comprovante(s3, dynamo, tx_id), timeout=180)
        assert prova["evento"]["resultado"] == "COMMIT"
        c.mostrar("comprovante-s3-dynamo", {"transferencia": r.json(), **prova, "contas": c.invariante()})

        api = next(a for a in gateway.get_rest_apis()["items"] if a["name"] == "iceibank-comprovantes")
        url = f"http://127.0.0.1:4566/_aws/execute-api/{api['id']}/local/comprovantes/"
        resposta = c.http.get(url + tx_id)
        assert resposta.status_code == 200 and resposta.json() == prova["evento"], resposta.text
        ausente = c.http.get(url + "identificador-ausente")
        assert ausente.status_code == 404, ausente.text
        c.mostrar("api-comprovante", {"url": url + tx_id, "http": resposta.status_code,
            "comprovante": resposta.json(), "naoEncontradoHttp": ausente.status_code})

        lote = {"Records": [
            {"messageId": "duplicada", "body": json.dumps(prova["evento"])},
            {"messageId": "invalida", "body": "{}"},
        ]}
        retorno = lamb.invoke(FunctionName="gerar-comprovante", Payload=json.dumps(lote).encode())
        with retorno["Payload"] as corpo:
            payload = json.loads(corpo.read())
        assert not retorno.get("FunctionError"), payload
        assert payload == {"batchItemFailures": [{"itemIdentifier": "invalida"}]}, payload
        depois = comprovante(s3, dynamo, tx_id)
        assert depois == prova
        c.mostrar("idempotencia-comprovante", {"txId": tx_id, "retornoDaLambda": payload,
            "objetoEIndiceInalterados": True, "etag": depois["etag"]})

        c.compose("--profile", "nuvem", "stop", "localstack")
        r = c.transferir("nuvem-fora", "1.00")
        assert r.status_code == 200 and r.json()["resultado"] == "COMMIT", r.text
        tx_fora = r.json()["txId"]
        def pendente():
            coordenacoes = c.api("GET", 2, "/2pc/transacoes", interno=True).json()["coordenacoes"]
            return next((t for t in coordenacoes if t["txId"] == tx_fora and not t["publicadoNuvem"]), None)
        assert esperar(pendente)
        esperar(lambda: any(
            e["tipo"] == "NUVEM_PUBLICACAO_FALHOU" and e.get("detalhes", {}).get("txId") == tx_fora
            for e in (json.loads(l) for l in c.logs(2).splitlines())))
        c.mostrar("nuvem-fora-do-ar", {"transferencia": r.json(), "outboxPendente": True,
            "docker": c.compose("--profile", "nuvem", "ps", "--all", "localstack"),
            "contas": c.invariante()})

        c.compose("--profile", "nuvem", "start", "localstack")
        esperar(lambda: c.http.get("http://127.0.0.1:4566/_localstack/health").status_code == 200)
        c.compose("--profile", "nuvem", "exec", "-T", "localstack", "sh", "/scripts/init.sh")
        recuperada = esperar(lambda: comprovante(s3, dynamo, tx_fora), timeout=180)
        esperar(lambda: not pendente())
        consulta = c.http.get(url + tx_fora)
        if consulta.status_code != 200:
            api = next(a for a in gateway.get_rest_apis()["items"] if a["name"] == "iceibank-comprovantes")
            url = f"http://127.0.0.1:4566/_aws/execute-api/{api['id']}/local/comprovantes/"
            consulta = c.http.get(url + tx_fora)
        assert consulta.status_code == 200 and consulta.json()["txId"] == tx_fora, consulta.text
        c.mostrar("outbox-recuperada", {"txId": tx_fora, "publicacaoConfirmada": True,
            "comprovante": recuperada["evento"], "apiHttp": consulta.status_code, "contas": c.invariante()})
        return c.resultados
    finally:
        c.salvar_logs()
        c.http.close()
        for cliente in clientes:
            cliente.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dados", type=Path, default=ROOT / ".local/sprint4" / ("nuvem-" + time.strftime("%Y%m%d-%H%M%S")))
    args = p.parse_args()
    executar(args.dados)
    print("Nuvem e outbox verificadas no LocalStack.", flush=True)


if __name__ == "__main__":
    main()
