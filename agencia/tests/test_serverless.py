"""Contratos boto3 verificados por Stubber. Integração LocalStack é separada."""
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import hashlib
import json
from pathlib import Path

import boto3
from botocore.response import StreamingBody
from botocore.stub import Stubber, ANY


def carregar(nome):
    arquivo = Path(__file__).resolve().parents[2] / "serverless" / nome / "handler.py"
    spec = spec_from_file_location(nome.replace("-", "_"), arquivo)
    modulo = module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_comprovante_duplicado_verifica_conteudo_e_indice(monkeypatch):
    modulo = carregar("gerar-comprovante")
    monkeypatch.setenv("BUCKET_COMPROVANTES", "iceibank-comprovantes")
    monkeypatch.setenv("TABELA_COMPROVANTES", "iceibank-comprovantes")
    evento = {"txId": "tx-teste", "resultado": "COMMIT", "valor": "10.00"}
    corpo = json.dumps(evento, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    resumo = hashlib.sha256(corpo).hexdigest()
    s3 = boto3.client("s3", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test")
    dynamo = boto3.client("dynamodb", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test")
    with Stubber(s3) as ss, Stubber(dynamo) as ds:
        ss.add_response("put_object", {}, {
            "Bucket": "iceibank-comprovantes", "Key": "comprovantes/tx-teste.json",
            "Body": corpo, "ContentType": "application/json", "IfNoneMatch": "*",
        })
        ds.add_response("put_item", {}, {"TableName": "iceibank-comprovantes",
            "Item": ANY, "ConditionExpression": "attribute_not_exists(txId)"})
        modulo.gravar(evento, s3, dynamo)
        ss.add_client_error("put_object", service_error_code="PreconditionFailed", http_status_code=412)
        ss.add_response("get_object", {"Body": StreamingBody(BytesIO(corpo), len(corpo))})
        ds.add_client_error("put_item", service_error_code="ConditionalCheckFailedException")
        ds.add_response("get_item", {"Item": {"sha256": {"S": resumo}}})
        modulo.gravar(evento, s3, dynamo)
        ss.assert_no_pending_responses()
        ds.assert_no_pending_responses()


def test_lote_reporta_apenas_mensagem_com_falha(monkeypatch):
    modulo = carregar("gerar-comprovante")
    from unittest.mock import Mock
    s3, dynamo = Mock(), Mock()
    monkeypatch.setattr(modulo, "clientes", lambda: (s3, dynamo))
    gravados = []
    monkeypatch.setattr(modulo, "gravar", lambda evento, *_: gravados.append(evento))
    event = {"Records": [
        {"messageId": "boa", "body": json.dumps({"Message": json.dumps({"txId": "ok", "resultado": "ABORT"})})},
        {"messageId": "ruim", "body": "json inválido"},
    ]}
    assert modulo.handler(event, None) == {"batchItemFailures": [{"itemIdentifier": "ruim"}]}
    assert gravados == [{"txId": "ok", "resultado": "ABORT"}]


def test_consulta_comprovante_inexistente_retorna_404(monkeypatch):
    modulo = carregar("consultar-comprovante")
    from unittest.mock import Mock
    dynamo, s3 = Mock(), Mock()
    dynamo.get_item.return_value = {}
    monkeypatch.setenv("AWS_ENDPOINT_URL", "http://localhost:4566")
    monkeypatch.setenv("TABELA_COMPROVANTES", "iceibank-comprovantes")
    monkeypatch.setattr(modulo.boto3, "client", lambda servico, **_: s3 if servico == "s3" else dynamo)
    resposta = modulo.handler({"pathParameters": {"txId": "ausente"}}, None)
    assert resposta["statusCode"] == 404
    assert "não encontrado" in json.loads(resposta["body"])["erro"]
