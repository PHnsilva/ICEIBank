"""Promessas duráveis, reserva de fundos e resolução de dúvida do 2PC."""
import asyncio
from decimal import Decimal

import httpx
from fastapi import HTTPException

from ..config import agencia_responsavel
from .falhas import falhar


class Participante:
    def __init__(self, estado, cliente, intervalo):
        self.estado = estado
        self.cliente = cliente
        self.intervalo = intervalo
        self.avisou_bloqueio = set()

    def _registrar(self, evento_tipo, **detalhes):
        self.estado.registro.registrar(evento_tipo, self.estado.relogio.evento_local(), detalhes)

    async def preparar(self, dados):
        estado = self.estado
        operacao = dados.operacao.model_dump(mode="json", by_alias=True)
        chave = f"{dados.tx_id}:{operacao['tipo']}"
        async with estado.lock:
            if dados.vetor_envio is not None:
                estado.relogio.ao_receber(dados.vetor_envio)
            existente = estado.participacoes.get(chave)
            if existente:
                if existente["operacao"] != operacao or existente["coordenador"] != dados.coordenador:
                    raise HTTPException(409, "Identificador reutilizado com outra operação ou coordenador.")
                return self._voto(existente)

            conta = estado.contas.get(operacao["idConta"])
            motivo = None
            if dados.tx_id in estado.decisoes:
                motivo = "A decisão desta transação já foi registrada."
            elif not conta or agencia_responsavel(operacao["idConta"]) != estado.agencia_id:
                motivo = "Conta não encontrada nesta agência."
            elif operacao["tipo"] == "DEBITO" and conta.disponivel < dados.operacao.valor:
                motivo = "Saldo disponível insuficiente."

            participacao = {
                "txId": dados.tx_id, "coordenador": dados.coordenador, "operacao": operacao,
                "estado": "ABORTADO" if motivo else "PREPARADO", "motivo": motivo,
            }
            if not motivo and operacao["tipo"] == "DEBITO":
                conta.reservado += dados.operacao.valor
            estado.participacoes[chave] = participacao
            estado.salvar()  # A promessa fica durável antes do voto.
            self._registrar("2PC_VOTO_NAO" if motivo else "2PC_VOTO_SIM",
                            txId=dados.tx_id, operacao=operacao, motivo=motivo)
            if not motivo:
                falhar(estado, "participante-apos-votar")
            return self._voto(participacao)

    def _voto(self, participacao):
        return {
            "voto": "NAO" if participacao["estado"] == "ABORTADO" else "SIM",
            "motivo": participacao["motivo"], "vetorEnvio": self.estado.relogio.ao_enviar(),
        }

    async def decidir(self, tx_id, decisao, vetor=None, consulta=False, coordenador=None):
        estado = self.estado
        async with estado.lock:
            if vetor is not None:
                estado.relogio.ao_receber(vetor)
            anterior = estado.decisoes.get(tx_id)
            if anterior and anterior != decisao:
                raise HTTPException(409, "Uma decisão durável não pode ser invertida.")
            minhas = [p for p in estado.participacoes.values() if p["txId"] == tx_id]
            if coordenador is not None and any(p["coordenador"] != coordenador for p in minhas):
                raise HTTPException(409, "A decisão deve vir da coordenadora original.")
            if decisao == "COMMIT" and (not minhas or any(p["estado"] == "ABORTADO" for p in minhas)):
                raise HTTPException(409, "COMMIT exige participação preparada com voto SIM.")
            falhar(estado, "participante-antes-de-aplicar")
            eventos = []
            for p in minhas:
                if p["estado"] != "PREPARADO":
                    continue
                op = p["operacao"]
                conta = estado.contas[op["idConta"]]
                valor = Decimal(op["valor"])
                if op["tipo"] == "DEBITO":
                    conta.reservado -= valor
                    if decisao == "COMMIT":
                        conta.saldo -= valor
                elif decisao == "COMMIT":
                    conta.saldo += valor
                p["estado"] = "COMMITADO" if decisao == "COMMIT" else "ABORTADO"
                eventos.append({"txId": tx_id, "idConta": conta.id, "tipo": op["tipo"], "valor": str(valor)})
            # Também grava ABORT desconhecido para rejeitar preparar atrasado.
            estado.decisoes[tx_id] = decisao
            estado.salvar()  # Saldo, reserva e resultado mudam juntos.
            for evento in eventos:
                self._registrar(f"2PC_{decisao}_APLICADO", **evento)
            if consulta:
                self._registrar("2PC_RESOLVIDA_POR_CONSULTA", txId=tx_id, decisao=decisao)
            return {"ok": True, "vetorEnvio": estado.relogio.ao_enviar(),
                    "saldos": {str(p["operacao"]["idConta"]): str(estado.contas[p["operacao"]["idConta"]].saldo)
                               for p in minhas if p["operacao"]["idConta"] in estado.contas}}

    async def resolver(self):
        async with self.estado.lock:
            duvidas = {(p["txId"], p["coordenador"]) for p in self.estado.participacoes.values()
                       if p["estado"] == "PREPARADO"}
        for tx_id, coordenador in duvidas:
            try:
                resultado = await self.cliente.enviar(coordenador, f"/2pc/status/{tx_id}")
                if resultado["decisao"] in ("COMMIT", "ABORT"):
                    await self.decidir(tx_id, resultado["decisao"], consulta=True, coordenador=coordenador)
                    self.avisou_bloqueio.discard(tx_id)
            except (httpx.HTTPError, ValueError, KeyError):
                if tx_id not in self.avisou_bloqueio:
                    self.avisou_bloqueio.add(tx_id)
                    self._registrar("2PC_BLOQUEADA_AGUARDANDO_COORDENADOR",
                                    txId=tx_id, coordenador=coordenador)

    async def executar(self):
        while True:
            await self.resolver()
            await asyncio.sleep(self.intervalo)
