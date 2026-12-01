"""API Gateway -> Lambda -> índice DynamoDB e comprovante S3."""
import json
import os
import re

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


def resposta(status, dados):
    return {"statusCode": status, "headers": {"Content-Type": "application/json"},
            "body": json.dumps(dados, ensure_ascii=False)}


def handler(event, context):
    tx_id = (event.get("pathParameters") or {}).get("txId", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", tx_id):
        return resposta(400, {"erro": "txId inválido."})
    opcoes = {"endpoint_url": os.environ["AWS_ENDPOINT_URL"],
              "region_name": os.environ.get("AWS_REGION", "us-east-1"),
              "config": Config(connect_timeout=2, read_timeout=3)}
    dynamo = boto3.client("dynamodb", **opcoes)
    s3 = boto3.client("s3", **opcoes)
    try:
        item = dynamo.get_item(TableName=os.environ["TABELA_COMPROVANTES"],
            Key={"txId": {"S": tx_id}}, ConsistentRead=True).get("Item")
        if not item:
            return resposta(404, {"erro": "Comprovante não encontrado."})
        corpo = s3.get_object(Bucket=item["bucket"]["S"], Key=item["chave"]["S"])["Body"]
        try:
            return resposta(200, json.loads(corpo.read()))
        finally:
            corpo.close()
    except ClientError:
        return resposta(503, {"erro": "Serviço de comprovantes temporariamente indisponível."})
    finally:
        s3.close()
        dynamo.close()
