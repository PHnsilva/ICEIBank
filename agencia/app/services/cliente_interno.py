"""HTTP entre agências, com segredo e timeout obrigatório."""
import httpx

from ..config import url_interna


class ClienteInterno:
    def __init__(self, token: str, timeout: float):
        self.http = httpx.AsyncClient(
            headers={"x-token-interno": token}, timeout=timeout, trust_env=False,
        )

    async def enviar(self, agencia: int, caminho: str, corpo=None, timeout=None):
        resposta = await self.http.request(
            "GET" if corpo is None else "POST", url_interna(agencia) + caminho,
            json=corpo, timeout=self.http.timeout if timeout is None else timeout,
        )
        resposta.raise_for_status()
        return resposta.json()

    async def fechar(self):
        await self.http.aclose()
