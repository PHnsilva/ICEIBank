"""Contrato do protocolo, com valores monetários e vetores validados."""
from typing import Annotated, Literal

from pydantic import Field
from .schemas import EsquemaBase, IdConta, ValorPositivo, Vetor, TransferenciaSolicitada

IdTransacao = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")]
IdAgencia = Annotated[int, Field(strict=True, ge=0, le=2)]


class Operacao2PC(EsquemaBase):
    tipo: Literal["DEBITO", "CREDITO"]
    id_conta: IdConta = Field(alias="idConta")
    valor: ValorPositivo


class Preparar(EsquemaBase):
    tx_id: IdTransacao = Field(alias="txId")
    operacao: Operacao2PC
    coordenador: IdAgencia
    vetor_envio: Vetor | None = Field(default=None, alias="vetorEnvio")


class Decidir(EsquemaBase):
    tx_id: IdTransacao = Field(alias="txId")
    decisao: Literal["COMMIT", "ABORT"]
    coordenador: IdAgencia | None = None
    vetor_envio: Vetor | None = Field(default=None, alias="vetorEnvio")


class Transferencia2PC(TransferenciaSolicitada):
    tx_id: IdTransacao | None = Field(default=None, alias="txId")
