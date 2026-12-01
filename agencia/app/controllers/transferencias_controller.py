"""Entrada pública JWT, encaminhada à líder que coordena o 2PC."""
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from ..auth import usuario_autenticado
from ..protocolo_schemas import Transferencia2PC
from .protocolo_controller import coordenar

router = APIRouter(tags=["transferências"])


@router.post("/transferencias", dependencies=[Depends(usuario_autenticado)])
async def transferir(dados: Transferencia2PC, request: Request):
    if dados.id_origem == dados.id_destino:
        raise HTTPException(400, "Origem e destino devem ser diferentes.")
    dados = dados.model_copy(update={"tx_id": dados.tx_id or str(uuid4())})
    lider = request.app.state.eleicao.lider
    if lider is None:
        return JSONResponse(status_code=503, content={
            "detail": "Sem líder disponível. Consulte o resultado pelo txId antes de tentar novamente.",
            "txId": dados.tx_id,
        })
    try:
        if lider == request.app.state.estado_agencia.agencia_id:
            return await coordenar(dados, request)
        return await request.app.state.cliente_interno.enviar(
            lider, "/2pc/coordenar", dados.model_dump(mode="json", by_alias=True), timeout=15,
        )
    except httpx.HTTPStatusError as erro:
        return JSONResponse(status_code=erro.response.status_code, content=erro.response.json())
    except (httpx.RequestError, ValueError):
        return JSONResponse(status_code=503, content={
            "detail": "Resposta do coordenador indisponível. O resultado pode ter sido decidido. Consulte o txId antes de repetir.",
            "txId": dados.tx_id, "coordenador": lider,
        })


@router.get("/transferencias/{tx_id}", dependencies=[Depends(usuario_autenticado)])
async def consultar_transferencia(tx_id: str, request: Request):
    """Consulta todas as agências, inclusive a coordenadora antiga após failover."""
    encontrados = []
    for agencia in range(3):
        try:
            dados = await request.app.state.cliente_interno.enviar(agencia, f"/2pc/status/{tx_id}")
            if not dados.get("desconhecida"):
                encontrados.append(dados)
        except (httpx.HTTPError, ValueError):
            continue
    if encontrados:
        return {"txId": tx_id, "coordenacoes": encontrados}
    raise HTTPException(503, "Transação ainda não localizada. Uma coordenadora pode estar indisponível.")
