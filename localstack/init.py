"""Provisiona somente o LocalStack da rede Docker do ICEIBank."""
import json
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ENDPOINT = "http://localhost:4566"
REGION = "us-east-1"
CONTA = "000000000000"
BUCKET = "iceibank-comprovantes"
TABELA = "iceibank-comprovantes"
SESSAO = boto3.Session(aws_access_key_id="test", aws_secret_access_key="test", region_name=REGION)


def cliente(servico):
    return SESSAO.client(servico, endpoint_url=ENDPOINT)


def main():
    sns, sqs, s3, db, iam, lamb, api = [cliente(s) for s in (
        "sns", "sqs", "s3", "dynamodb", "iam", "lambda", "apigateway",
    )]
    topico = sns.create_topic(Name="iceibank-transferencias")["TopicArn"]
    dlq = sqs.create_queue(QueueName="iceibank-comprovantes-dlq")["QueueUrl"]
    dlq_arn = sqs.get_queue_attributes(QueueUrl=dlq, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    fila = sqs.create_queue(QueueName="iceibank-comprovantes", Attributes={
        "VisibilityTimeout": "120",
        "RedrivePolicy": json.dumps({"deadLetterTargetArn": dlq_arn, "maxReceiveCount": "5"}),
    })["QueueUrl"]
    arn_fila = sqs.get_queue_attributes(QueueUrl=fila, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    sqs.set_queue_attributes(QueueUrl=fila, Attributes={"Policy": json.dumps({
        "Version": "2012-10-17", "Statement": [{
            "Effect": "Allow", "Principal": {"Service": "sns.amazonaws.com"},
            "Action": "sqs:SendMessage", "Resource": arn_fila,
            "Condition": {"ArnEquals": {"aws:SourceArn": topico}},
        }],
    })})
    sns.subscribe(TopicArn=topico, Protocol="sqs", Endpoint=arn_fila)
    s3.create_bucket(Bucket=BUCKET)
    try:
        db.create_table(TableName=TABELA, BillingMode="PAY_PER_REQUEST",
                        AttributeDefinitions=[{"AttributeName": "txId", "AttributeType": "S"}],
                        KeySchema=[{"AttributeName": "txId", "KeyType": "HASH"}])
    except db.exceptions.ResourceInUseException:
        pass
    db.get_waiter("table_exists").wait(TableName=TABELA)
    papel_nome = "iceibank-comprovantes"
    try:
        papel = iam.create_role(RoleName=papel_nome, AssumeRolePolicyDocument=json.dumps({
            "Version": "2012-10-17", "Statement": [{"Effect": "Allow",
                "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}],
        }))["Role"]["Arn"]
    except iam.exceptions.EntityAlreadyExistsException:
        papel = iam.get_role(RoleName=papel_nome)["Role"]["Arn"]
    iam.put_role_policy(RoleName=papel_nome, PolicyName="recursos-iceibank",
        PolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": [
            {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject"],
             "Resource": f"arn:aws:s3:::{BUCKET}/comprovantes/*"},
            {"Effect": "Allow", "Action": ["dynamodb:GetItem", "dynamodb:PutItem"],
             "Resource": f"arn:aws:dynamodb:{REGION}:{CONTA}:table/{TABELA}"},
            {"Effect": "Allow", "Action": ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"],
             "Resource": arn_fila},
            {"Effect": "Allow", "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
             "Resource": f"arn:aws:logs:{REGION}:{CONTA}:log-group:/aws/lambda/*"},
        ]}))
    for nome in ("gerar-comprovante", "consultar-comprovante"):
        pacote = Path(f"/serverless/{nome}.zip").read_bytes()
        try:
            lamb.create_function(FunctionName=nome, Runtime="python3.12", Role=papel,
                Handler="handler.handler", Code={"ZipFile": pacote}, Timeout=20,
                Environment={"Variables": {
                    "AWS_ENDPOINT_URL": "http://localstack:4566",
                    "BUCKET_COMPROVANTES": BUCKET, "TABELA_COMPROVANTES": TABELA,
                }})
        except lamb.exceptions.ResourceConflictException:
            lamb.update_function_code(FunctionName=nome, ZipFile=pacote)
            lamb.get_waiter("function_updated_v2").wait(FunctionName=nome)
        lamb.get_waiter("function_active_v2").wait(FunctionName=nome)
    mapeamentos = lamb.list_event_source_mappings(FunctionName="gerar-comprovante",
                                                  EventSourceArn=arn_fila)["EventSourceMappings"]
    if not mapeamentos:
        lamb.create_event_source_mapping(FunctionName="gerar-comprovante", EventSourceArn=arn_fila,
            BatchSize=10, FunctionResponseTypes=["ReportBatchItemFailures"])
    existentes = api.get_rest_apis()["items"]
    rest = next((a for a in existentes if a["name"] == "iceibank-comprovantes"), None)
    rest = rest or api.create_rest_api(name="iceibank-comprovantes")
    api_id = rest["id"]
    recursos = api.get_resources(restApiId=api_id)["items"]
    raiz = next(r for r in recursos if r["path"] == "/")
    comprovantes = next((r for r in recursos if r["path"] == "/comprovantes"), None)
    comprovantes = comprovantes or api.create_resource(restApiId=api_id, parentId=raiz["id"], pathPart="comprovantes")
    recurso = next((r for r in recursos if r["path"] == "/comprovantes/{txId}"), None)
    recurso = recurso or api.create_resource(restApiId=api_id, parentId=comprovantes["id"], pathPart="{txId}")
    try:
        api.put_method(restApiId=api_id, resourceId=recurso["id"], httpMethod="GET", authorizationType="NONE")
    except api.exceptions.ConflictException:
        pass
    lambda_arn = f"arn:aws:lambda:{REGION}:{CONTA}:function:consultar-comprovante"
    api.put_integration(restApiId=api_id, resourceId=recurso["id"], httpMethod="GET", type="AWS_PROXY",
        integrationHttpMethod="POST",
        uri=f"arn:aws:apigateway:{REGION}:lambda:path/2015-03-31/functions/{lambda_arn}/invocations")
    try:
        lamb.add_permission(FunctionName="consultar-comprovante", StatementId="api-comprovantes",
            Action="lambda:InvokeFunction", Principal="apigateway.amazonaws.com",
            SourceArn=f"arn:aws:execute-api:{REGION}:{CONTA}:{api_id}/*/GET/comprovantes/*")
    except lamb.exceptions.ResourceConflictException:
        pass
    api.create_deployment(restApiId=api_id, stageName="local")
    print("SNS_TOPIC_ARN=" + topico)
    print(f"API_COMPROVANTES=http://localhost:4566/_aws/execute-api/{api_id}/local/comprovantes/")


if __name__ == "__main__":
    main()
