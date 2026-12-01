"""Rotas internas do 2PC, protegidas pelo token compartilhado."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from ..auth import autenticacao_interna
from ..protocolo_schemas import Preparar, Decidir, Transferencia2PC

router = APIRouter(prefix="/2pc", tags=["2PC"], dependencies=[Depends(autenticacao_interna)])


@router.post("/preparar")
async def preparar(dados: Preparar, request: Request):
    return await request.app.state.participante.preparar(dados)


@router.post("/decidir")
async def decidir(dados: Decidir, request: Request):
    return await request.app.state.participante.decidir(dados.tx_id, dados.decisao, dados.vetor_envio, coordenador=dados.coordenador)


@router.get("/status/{tx_id}")
async def status(tx_id: str, request: Request):
    return request.app.state.coordenador.status(tx_id)


@router.get("/transacoes")
async def transacoes(request: Request):
    estado = request.app.state.estado_agencia
    async with estado.lock:
        return {
            "coordenacoes": list(estado.coordenacoes.values()),
            "participacoes": list(estado.participacoes.values()),
            "vetor": estado.relogio.valor,
        }


@router.post("/coordenar")
async def coordenar(dados: Transferencia2PC, request: Request):
    if dados.id_origem == dados.id_destino:
        raise HTTPException(400, "Origem e destino devem ser diferentes.")
    if not dados.tx_id:
        raise HTTPException(422, "Informe txId.")
    if request.app.state.eleicao.lider != request.app.state.estado_agencia.agencia_id:
        raise HTTPException(409, "Esta agência não é a líder.")
    resultado = await request.app.state.coordenador.coordenar(dados)
    if resultado["resultado"] == "ABORT":
        return JSONResponse(status_code=422, content={**resultado, "detail": " ".join(resultado["motivos"]) or resultado["mensagem"]})
    return resultado
