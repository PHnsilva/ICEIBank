"""Contas, reservas, votos e decisões no mesmo snapshot durável."""
from asyncio import Lock
from dataclasses import dataclass
from decimal import Decimal
import json
from uuid import UUID, uuid4

from .schemas import ContaComVetor, OperacaoPendente
from .services.armazenamento import gravar_atomico
from .services.registro_eventos import RegistroEventos
from .services.relogio_vetorial import RelogioVetorial


@dataclass
class Conta:
    id: int
    nome_aluno: str
    saldo: Decimal
    reservado: Decimal = Decimal("0.00")

    @property
    def disponivel(self):
        return self.saldo - self.reservado


class EstadoAgencia:
    def __init__(self, agencia_id: int, relogio: RelogioVetorial, registro: RegistroEventos):
        self.agencia_id = agencia_id
        self.relogio = relogio
        self.registro = registro
        self.caminho = registro.caminho.with_name(f"estado-agencia-{agencia_id}.json")
        self.versao = uuid4()
        self.lock = Lock()
        self.contas: dict[int, Conta] = {}
        self.sincronizacoes: dict[tuple[int, UUID], tuple[OperacaoPendente, ContaComVetor]] = {}
        self.coordenacoes: dict[str, dict] = {}
        self.participacoes: dict[str, dict] = {}
        self.decisoes: dict[str, str] = {}
        self.creditos_recebidos: set[str] = set()
        self._ultimo_snapshot = json.dumps(self._dados())
        if self.caminho.exists():
            self._restaurar(json.loads(self.caminho.read_text(encoding="utf-8")))
            self._ultimo_snapshot = json.dumps(self._dados())

    def _dados(self):
        return {
            "schema": 1, "agencia": self.agencia_id,
            "contas": [{
                "id": c.id, "nome": c.nome_aluno, "saldo": str(c.saldo), "reservado": str(c.reservado),
            } for c in self.contas.values()],
            "sincronizacoes": [{
                "idConta": conta, "operacaoId": str(op), "pedido": pedido.model_dump(mode="json", by_alias=True),
                "resultado": resultado.model_dump(mode="json", by_alias=True),
            } for (conta, op), (pedido, resultado) in self.sincronizacoes.items()],
            "coordenacoes": self.coordenacoes, "participacoes": self.participacoes,
            "decisoes": self.decisoes, "creditosRecebidos": sorted(self.creditos_recebidos),
        }

    def _restaurar(self, dados):
        if dados["schema"] != 1 or dados["agencia"] != self.agencia_id:
            raise ValueError("Snapshot incompatível com a agência.")
        self.contas = {
            c["id"]: Conta(c["id"], c["nome"], Decimal(c["saldo"]), Decimal(c.get("reservado", "0")))
            for c in dados["contas"]
        }
        if any(c.saldo < 0 or c.reservado < 0 or c.reservado > c.saldo for c in self.contas.values()):
            raise ValueError("Saldo ou reserva inválidos no snapshot.")
        self.sincronizacoes = {
            (c["idConta"], UUID(c["operacaoId"])): (
                OperacaoPendente.model_validate(c["pedido"]), ContaComVetor.model_validate(c["resultado"]),
            ) for c in dados.get("sincronizacoes", [])
        }
        # Coordenações podem estar aguardando HTTP: preservar suas referências.
        def restaurar_em_lugar(atual, salvo):
            if isinstance(atual, dict) and isinstance(salvo, dict):
                for chave in list(atual):
                    if chave not in salvo:
                        del atual[chave]
                for chave, valor in salvo.items():
                    atual[chave] = restaurar_em_lugar(atual.get(chave), valor)
                return atual
            if isinstance(atual, list) and isinstance(salvo, list):
                atual[:] = [restaurar_em_lugar(atual[i] if i < len(atual) else None, v)
                            for i, v in enumerate(salvo)]
                return atual
            return salvo
        restaurar_em_lugar(self.coordenacoes, dados.get("coordenacoes", {}))
        self.participacoes = dados.get("participacoes", {})
        self.decisoes = dados.get("decisoes", {})
        self.creditos_recebidos = set(dados.get("creditosRecebidos", []))

    def salvar(self):
        # Chamado sob estado.lock. O rollback evita continuar com mutação
        # somente em memória quando a gravação falha.
        dados = self._dados()
        try:
            gravar_atomico(self.caminho, dados)
        except OSError:
            salvo = self.caminho.read_text(encoding="utf-8") if self.caminho.exists() else self._ultimo_snapshot
            self._restaurar(json.loads(salvo))
            raise
        self._ultimo_snapshot = json.dumps(dados)
