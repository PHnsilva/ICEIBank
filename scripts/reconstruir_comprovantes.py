"""Reconstrói a projeção de comprovantes no LocalStack a partir de decisões duráveis."""
import hashlib
import json
import time
from urllib.parse import urlsplit

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from dotenv import dotenv_values
import httpx

from scripts.ambiente_apresentacao import ROOT


def reconstruir(timeout=120):
    config = dotenv_values(ROOT / ".env")
    endpoint = config.get("AWS_ENDPOINT_URL", "http://127.0.0.1:4566")
    if urlsplit(endpoint).hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("Este comando opera somente no LocalStack deste computador.")
    topico = config.get("SNS_TOPIC_ARN")
    if not topico or not config.get("TOKEN_INTERNO"):
        raise ValueError("Prepare a nuvem e o token interno antes da reconstrução.")
    base = int(config.get("PORTA_PUBLICA_BASE", 4078))
    sessoes = boto3.Session(aws_access_key_id="test", aws_secret_access_key="test", region_name="us-east-1")
    clientes = [sessoes.client(s, endpoint_url=endpoint,
        config=Config(connect_timeout=2, read_timeout=60, retries={"max_attempts": 3}))
        for s in ("sns", "s3", "dynamodb")]
    sns, s3, db = clientes
    try:
        eventos = {}
        with httpx.Client(timeout=4, trust_env=False, headers={"x-token-interno": config["TOKEN_INTERNO"]}) as http:
            for agencia in range(3):
                r = http.get(f"http://127.0.0.1:{base+agencia}/2pc/transacoes")
                r.raise_for_status()
                for c in r.json()["coordenacoes"]:
                    if c["decisao"]:
                        e = {"txId": c["txId"], "resultado": c["decisao"], "coordenador": agencia, **c["pedido"]}
                        if c["txId"] in eventos and eventos[c["txId"]] != e:
                            raise ValueError("Coordenadoras possuem decisões divergentes para o mesmo txId.")
                        eventos[c["txId"]] = e

        def existe(evento):
            tx = evento["txId"]
            esperado = hashlib.sha256(json.dumps(evento, sort_keys=True, separators=(",", ":"),
                ensure_ascii=False).encode()).hexdigest()
            try:
                objeto = s3.get_object(Bucket="iceibank-comprovantes", Key=f"comprovantes/{tx}.json")
                with objeto["Body"] as corpo:
                    if hashlib.sha256(corpo.read()).hexdigest() != esperado:
                        raise ValueError("Conteúdo de comprovante diverge da decisão durável.")
                indice = db.get_item(TableName="iceibank-comprovantes",
                    Key={"txId": {"S": tx}}, ConsistentRead=True).get("Item", {})
                if indice and indice.get("sha256") != {"S": esperado}:
                    raise ValueError("Índice do comprovante diverge da decisão durável.")
                return bool(indice)
            except ClientError as erro:
                if erro.response["Error"]["Code"] in {"NoSuchKey", "404", "ResourceNotFoundException"}:
                    return False
                raise

        ausentes = [e for e in eventos.values() if not existe(e)]
        for evento in ausentes:
            sns.publish(TopicArn=topico, Message=json.dumps(evento))
        limite = time.monotonic() + timeout
        faltam = ausentes
        while faltam:
            faltam = [e for e in faltam if not existe(e)]
            if faltam and time.monotonic() >= limite:
                raise TimeoutError(f"Comprovantes ainda não gerados: {len(faltam)}")
            if faltam:
                time.sleep(.5)
        return {"decisoesVerificadas": len(eventos), "eventosReenviados": len(ausentes),
                "comprovantesAusentes": 0, "saldosAlterados": False}
    finally:
        for cliente in clientes:
            cliente.close()


if __name__ == "__main__":
    print(json.dumps(reconstruir(), ensure_ascii=False, indent=2))
