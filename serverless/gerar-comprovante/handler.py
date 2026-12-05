"""SQS -> comprovante imutável no S3 e índice idempotente no DynamoDB."""
import hashlib
import json
import os
import re

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


def clientes():
    opcoes = {
        "endpoint_url": os.environ["AWS_ENDPOINT_URL"],
        "region_name": os.environ.get("AWS_REGION", "us-east-1"),
        "config": Config(connect_timeout=2, read_timeout=3),
    }
    return boto3.client("s3", **opcoes), boto3.client("dynamodb", **opcoes)


def gravar(evento, s3, dynamo):
    tx_id = evento["txId"]
    if not isinstance(tx_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", tx_id):
        raise ValueError("txId inválido.")
    if evento["resultado"] not in ("COMMIT", "ABORT"):
        raise ValueError("Decisão inválida.")
    conteudo = json.dumps(evento, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    resumo = hashlib.sha256(conteudo).hexdigest()
    bucket = os.environ["BUCKET_COMPROVANTES"]
    chave = f"comprovantes/{tx_id}.json"
    try:
        s3.put_object(Bucket=bucket, Key=chave, Body=conteudo, ContentType="application/json",
                      IfNoneMatch="*")
    except ClientError as erro:
        if erro.response["Error"]["Code"] not in ("PreconditionFailed", "412"):
            raise
        existente = s3.get_object(Bucket=bucket, Key=chave)["Body"]
        try:
            if hashlib.sha256(existente.read()).hexdigest() != resumo:
                raise ValueError("Outro comprovante já usa este txId.")
        finally:
            existente.close()
    item = {"txId": {"S": tx_id}, "resultado": {"S": evento["resultado"]},
            "bucket": {"S": bucket}, "chave": {"S": chave}, "sha256": {"S": resumo}}
    try:
        dynamo.put_item(TableName=os.environ["TABELA_COMPROVANTES"], Item=item,
                        ConditionExpression="attribute_not_exists(txId)")
    except ClientError as erro:
        if erro.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        existente = dynamo.get_item(
            TableName=os.environ["TABELA_COMPROVANTES"],
            Key={"txId": {"S": tx_id}}, ConsistentRead=True,
        ).get("Item", {})
        if existente.get("sha256") != {"S": resumo}:
            raise ValueError("Índice de comprovante divergente.") from erro


def handler(event, context):
    s3, dynamo = clientes()
    falhas = []
    try:
        for registro in event.get("Records", []):
            try:
                mensagem = json.loads(registro["body"])
                evento = json.loads(mensagem["Message"]) if "Message" in mensagem else mensagem
                gravar(evento, s3, dynamo)
            except Exception:
                falhas.append({"itemIdentifier": registro["messageId"]})
        return {"batchItemFailures": falhas}
    finally:
        s3.close()
        dynamo.close()
