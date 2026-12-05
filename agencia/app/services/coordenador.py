"""Coordenador 2PC, recuperação por aborto presumido e reentrega."""
import asyncio

import httpx
from fastapi import HTTPException

from ..config import agencia_responsavel


class Coordenador:
    def __init__(self, estado, cliente, timeout, intervalo):
        self.estado = estado
        self.cliente = cliente
        self.timeout = timeout
        self.intervalo = intervalo
        self.execucao = asyncio.Lock()
        self.entrega = asyncio.Lock()

    def _registrar(self, tipo, **dados):
        self.estado.registro.registrar(tipo, self.estado.relogio.evento_local(), dados)

    def recuperar(self):
        mudou = []
        for coord in self.estado.coordenacoes.values():
            if coord["estado"] == "PREPARANDO":
                coord["estado"], coord["decisao"] = "DECIDIDA", "ABORT"
                mudou.append(coord["txId"])
        if mudou:
            self.estado.salvar()
        for tx_id in mudou:
            self._registrar("2PC_ABORTO_PRESUMIDO", txId=tx_id)

    def status(self, tx_id):
        coord = self.estado.coordenacoes.get(tx_id)
        if coord:
            return {"txId": tx_id, "decisao": coord["decisao"] or "EM_ANDAMENTO",
                    "estado": coord["estado"], "coordenador": self.estado.agencia_id}
        return {"txId": tx_id, "decisao": "ABORT", "desconhecida": True}

    async def _votar(self, coord, participante):
        tx_id = coord["txId"]
        vetor = self.estado.relogio.ao_enviar()
        self.estado.registro.registrar("2PC_PREPARAR_ENVIADO", vetor,
                                      {"txId": tx_id, "para": participante["agencia"]})
        try:
            resposta = await self.cliente.enviar(participante["agencia"], "/2pc/preparar", {
                "txId": tx_id, "coordenador": self.estado.agencia_id,
                "operacao": participante["operacao"], "vetorEnvio": vetor,
            }, timeout=self.timeout)
            self.estado.relogio.ao_receber(resposta["vetorEnvio"])
            participante["voto"] = "SIM" if resposta.get("voto") == "SIM" else "NAO"
            participante["motivo"] = resposta.get("motivo")
        except (httpx.HTTPError, KeyError, ValueError):
            participante["voto"] = "NAO"
            participante["motivo"] = "Agência não respondeu a tempo ou enviou resposta inválida."
            self._registrar("2PC_VOTO_TIMEOUT", txId=tx_id, agencia=participante["agencia"])

    async def _entregar(self, coord):
        async with self.entrega:
            for participante in coord["participantes"]:
                if participante["confirmou"]:
                    continue
                try:
                    resposta = await self.cliente.enviar(participante["agencia"], "/2pc/decidir", {
                        "txId": coord["txId"], "decisao": coord["decisao"],
                        "coordenador": self.estado.agencia_id,
                        "vetorEnvio": self.estado.relogio.ao_enviar(),
                    }, timeout=self.timeout)
                    if resposta.get("ok") is not True:
                        continue
                    self.estado.relogio.ao_receber(resposta["vetorEnvio"])
                    async with self.estado.lock:
                        participante["confirmou"] = True
                        participante["saldos"] = resposta.get("saldos", {})
                        self.estado.salvar()
                except (httpx.HTTPError, ValueError, KeyError):
                    continue
            if coord["estado"] == "DECIDIDA" and all(p["confirmou"] for p in coord["participantes"]):
                async with self.estado.lock:
                    coord["estado"] = "CONCLUIDA"
                    self.estado.salvar()
                self._registrar("2PC_CONCLUIDA", txId=coord["txId"], decisao=coord["decisao"])

    async def coordenar(self, dados):
        from .falhas import falhar

        pedido = dados.model_dump(mode="json", by_alias=True, exclude={"tx_id"})
        async with self.execucao:
            async with self.estado.lock:
                anterior = self.estado.coordenacoes.get(dados.tx_id)
                if anterior:
                    if anterior["pedido"] != pedido:
                        raise HTTPException(409, "txId já utilizado com outro pedido.")
                    return self.resumo(anterior)
                coord = {
                    "txId": dados.tx_id, "pedido": pedido, "estado": "PREPARANDO", "decisao": None,
                    "publicadoNuvem": False,
                    "participantes": [{
                        "agencia": agencia_responsavel(conta),
                        "operacao": {"tipo": tipo, "idConta": conta, "valor": str(dados.valor)},
                        "voto": None, "motivo": None, "confirmou": False,
                    } for tipo, conta in (("DEBITO", dados.id_origem), ("CREDITO", dados.id_destino))],
                }
                self.estado.coordenacoes[dados.tx_id] = coord
                self.estado.salvar()
            self._registrar("2PC_INICIO", txId=dados.tx_id, **pedido)
            await asyncio.gather(*(self._votar(coord, p) for p in coord["participantes"]))
            falhar(self.estado, "coordenador-antes-de-decidir")
            async with self.estado.lock:
                coord["decisao"] = "COMMIT" if all(p["voto"] == "SIM" for p in coord["participantes"]) else "ABORT"
                coord["estado"] = "DECIDIDA"
                self.estado.salvar()  # Ponto sem volta. Inclui a outbox no mesmo snapshot.
            self._registrar("2PC_DECISAO_" + coord["decisao"], txId=dados.tx_id)
            falhar(self.estado, "coordenador-apos-decidir")
            await self._entregar(coord)
            return self.resumo(coord)

    def resumo(self, coord):
        pendentes = sorted({p["agencia"] for p in coord["participantes"] if not p["confirmou"]})
        abortada = coord["decisao"] == "ABORT"
        pedido = coord["pedido"]
        retorno = {
            **pedido, "txId": coord["txId"], "coordenador": self.estado.agencia_id,
            "resultado": coord["decisao"], "estado": coord["estado"],
            "status": "abortada" if abortada else "pendente" if pendentes else "concluida",
            "pendentesDeConfirmacao": pendentes,
            "motivos": [p["motivo"] for p in coord["participantes"] if p["motivo"]],
            "mensagem": "Transferência abortada." if abortada else (
                "Decisão COMMIT gravada. Aguardando confirmação dos participantes." if pendentes else
                "Transferência concluída pelo 2PC."
            ),
        }
        for participante in coord["participantes"]:
            op = participante["operacao"]
            saldo = participante.get("saldos", {}).get(str(op["idConta"]))
            if saldo is not None:
                retorno["saldoOrigem" if op["tipo"] == "DEBITO" else "saldoDestino"] = saldo
        return retorno

    async def executar(self):
        while True:
            for coord in list(self.estado.coordenacoes.values()):
                if coord["estado"] == "DECIDIDA":
                    await self._entregar(coord)
            await asyncio.sleep(self.intervalo)
