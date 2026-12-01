"""Outbox de comprovantes. Publicação fora do caminho do 2PC."""
import asyncio
from copy import deepcopy
import json
import os
from urllib.parse import urlsplit

from .eleicao import _segundos_configurados


class EventosNuvem:
    def __init__(self, estado):
        self.estado = estado
        self.topico = os.environ.get("SNS_TOPIC_ARN", "")
        self.endpoint = os.environ.get("AWS_ENDPOINT_URL", "")
        self.intervalo = _segundos_configurados("NUVEM_REENTREGA_SEGUNDOS", 3)
        if self.topico and (not self.endpoint or urlsplit(self.endpoint).hostname not in {
            "localstack", "localhost", "127.0.0.1", "host.docker.internal",
        }):
            raise ValueError("Configure AWS_ENDPOINT_URL para o emulador local.")

    def _publicar(self, evento):
        import boto3
        from botocore.config import Config

        cliente = boto3.client(
            "sns", endpoint_url=self.endpoint,
            region_name=os.environ.get("AWS_REGION", "us-east-1"),
            aws_access_key_id="test", aws_secret_access_key="test",
            config=Config(connect_timeout=0.4, read_timeout=0.7, retries={"max_attempts": 0}),
        )
        try:
            cliente.publish(TopicArn=self.topico, Message=json.dumps(evento))
        finally:
            cliente.close()

    async def entregar(self):
        if not self.topico:
            return
        async with self.estado.lock:
            eventos = [deepcopy(c) for c in self.estado.coordenacoes.values()
                       if c["decisao"] and not c["publicadoNuvem"]]
        for coord in eventos:
            evento = {"txId": coord["txId"], "resultado": coord["decisao"],
                      "coordenador": self.estado.agencia_id, **coord["pedido"]}
            try:
                await asyncio.to_thread(self._publicar, evento)
            except Exception as erro:
                self.estado.registro.registrar("NUVEM_PUBLICACAO_FALHOU",
                    self.estado.relogio.evento_local(),
                    {"txId": coord["txId"], "classe": type(erro).__name__})
                continue
            async with self.estado.lock:
                self.estado.coordenacoes[coord["txId"]]["publicadoNuvem"] = True
                self.estado.salvar()

    async def executar(self):
        while True:
            await self.entregar()
            await asyncio.sleep(self.intervalo)
