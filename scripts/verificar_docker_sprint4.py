"""Validação real do Compose; preserva volumes e usa contas próprias do ensaio."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
import os
from pathlib import Path
import subprocess
import time

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def esperar(funcao, timeout=60):
    limite = time.monotonic() + timeout
    ultimo = None
    while time.monotonic() < limite:
        try:
            resultado = funcao()
            if resultado:
                return resultado
        except (httpx.HTTPError, KeyError, ValueError) as erro:
            ultimo = erro
        time.sleep(.3)
    raise AssertionError(f"Estado esperado não observado: {ultimo}")


class EnsaioDocker:
    def __init__(self, pasta, observador=None):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=False)
        self.env = {**os.environ, **{k: v for k, v in dotenv_values(ROOT / ".env").items() if v is not None}}
        self.env.update({"COMPOSE_PROGRESS": "plain"})
        self.http = httpx.Client(timeout=25, trust_env=False)
        self.token = self.env["TOKEN_INTERNO"]
        self.observador = observador
        self.resultados = []
        self.prefixo = "s4-" + time.strftime("%Y%m%d-%H%M%S")
        self.base = int(time.time()) % 100000 * 3 + 30000
        self.ids = [self.base + i for i in range(4)]

    def docker(self, *args):
        r = subprocess.run(["docker", *args], cwd=ROOT, env=self.env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            raise RuntimeError(f"Docker {args[0]} falhou: {r.stderr[-2500:]}")
        return r.stdout.strip()

    def compose(self, *args):
        return self.docker("compose", *args)

    def id_container(self, agencia):
        return self.compose("ps", "--all", "--quiet", f"agencia-{agencia}")

    def inspecionar(self, agencia):
        return json.loads(self.docker("inspect", self.id_container(agencia)))[0]

    def api(self, metodo, agencia, caminho, json=None, interno=False):
        return self.http.request(metodo, f"http://127.0.0.1:{4078 + agencia}{caminho}",
            headers={"x-token-interno": self.token} if interno else None, json=json)

    def login(self):
        r = self.api("POST", 0, "/auth/login", {
            "usuario": self.env["LOGIN_USUARIO"], "senha": "iceibank-sprint1"})
        r.raise_for_status()
        self.http.headers["Authorization"] = "Bearer " + r.json()["access_token"]

    def lider(self, ids=(0, 1, 2), lider=2):
        return all(self.api("GET", i, "/bully/lider").json()["liderAtual"] == lider for i in ids)

    def contas(self):
        contas = {}
        for id in self.ids:
            r = self.api("GET", id % 3, f"/contas/{id}")
            r.raise_for_status()
            contas[id] = r.json()
        return contas

    def invariante(self):
        contas = self.contas()
        assert sum(Decimal(c["saldo"]) for c in contas.values()) == Decimal("400.00"), contas
        assert all(Decimal(c["reservado"]) == 0 for c in contas.values()), contas
        return contas

    def transferir(self, nome, valor="10.00"):
        return self.api("POST", 1, "/transferencias", {
            "txId": self.prefixo + "-" + nome, "idOrigem": self.ids[0],
            "idDestino": self.ids[1], "valor": valor})

    def concluida(self, nome, decisao):
        r = self.api("GET", 2, f"/2pc/status/{self.prefixo}-{nome}", interno=True)
        return r.status_code == 200 and r.json().get("estado") == "CONCLUIDA" and r.json()["decisao"] == decisao

    def logs(self, agencia):
        return self.compose("exec", "-T", f"agencia-{agencia}", "cat", f"/dados/eventos-agencia-{agencia}.jsonl")

    def mostrar(self, nome, dados):
        registro = {"nome": nome, "data": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "contasDoEnsaio": self.ids, "dados": dados}
        self.resultados.append(registro)
        (self.pasta / f"{nome}.json").write_text(json_dados(registro), encoding="utf-8")
        (self.pasta / "resultados.json").write_text(json_dados(self.resultados), encoding="utf-8")
        print(f"Confirmado: {nome}", flush=True)
        if self.observador:
            self.observador(nome, self, dados)

    def configurar_falha(self, agencia, ponto):
        self.env[f"FALHA_2PC_{agencia}"] = ponto
        if ponto:
            # Somente o marcador conhecido do ensaio, no volume da agência.
            self.compose("exec", "-T", f"agencia-{agencia}", "python", "-c",
                f"from pathlib import Path; Path('/dados/falha-{agencia}-{ponto}.consumida').unlink(missing_ok=True)")
        self.compose("up", "-d", "--no-deps", "--force-recreate", f"agencia-{agencia}")
        esperar(lambda: self.api("GET", agencia, "/saude").status_code == 200)
        esperar(self.lider)

    def salvar_logs(self):
        for agencia in range(3):
            try:
                (self.pasta / f"eventos-agencia-{agencia}.jsonl").write_text(self.logs(agencia), encoding="utf-8")
            except Exception:
                pass


def json_dados(dados):
    return json.dumps(dados, ensure_ascii=False, indent=2)


def executar(pasta, observador=None):
    c = EnsaioDocker(pasta, observador)
    try:
        esperar(c.lider)
        c.login()
        for id in c.ids:
            r = c.api("POST", id % 3, "/contas",
                {"id": id, "nomeAluno": "Demonstração Docker Sprint 4", "saldoInicial": "100.00"})
            assert r.status_code == 201, r.text
        c.mostrar("compose-up", {"comando": "docker compose ps", "saida": c.compose("ps")})

        r = c.transferir("commit")
        assert r.status_code == 200 and r.json()["resultado"] == "COMMIT", r.text
        esperar(lambda: c.concluida("commit", "COMMIT"))
        assert c.transferir("commit").json()["resultado"] == "COMMIT"
        c.mostrar("2pc-commit", {"resposta": r.json(), "contas": c.invariante()})
        c.compose("restart", "agencia-0")
        esperar(lambda: c.api("GET", 0, f"/contas/{c.ids[0]}").json().get("saldo") == "90.00")
        c.mostrar("persistencia-volume", {"aposDockerComposeRestart": c.invariante()})

        sem = httpx.get("http://127.0.0.1:4078/2pc/transacoes", trust_env=False)
        assert sem.status_code == 401
        assert httpx.get("http://127.0.0.1:4078/bully/lider", trust_env=False).status_code == 200
        c.mostrar("token-interno-401", {"rota": "/2pc/transacoes", "http": sem.status_code, "resposta": sem.json()})
        r = c.transferir("insuficiente", "999.00")
        assert r.status_code == 422 and r.json()["resultado"] == "ABORT", r.text
        c.mostrar("2pc-abort", {"resposta": r.json(), "contas": c.invariante()})

        c.compose("stop", "agencia-1")
        r = c.api("POST", 0, "/transferencias", {
            "txId": c.prefixo + "-cenario-1", "idOrigem": c.ids[0], "idDestino": c.ids[1], "valor": "10.00"})
        assert r.status_code == 422, r.text
        c.compose("start", "agencia-1")
        esperar(lambda: c.concluida("cenario-1", "ABORT"))
        c.mostrar("participante-fora-do-ar", {"http": r.status_code, "contas": c.invariante()})

        for numero, agencia, ponto, decisao, nome in (
            (2, 0, "participante-apos-votar", "ABORT", "falha-participante"),
            (3, 2, "coordenador-antes-de-decidir", "ABORT", "falha-coordenador"),
            (4, 2, "coordenador-apos-decidir", "COMMIT", "commit-apos-queda"),
        ):
            c.configurar_falha(agencia, ponto)
            r = c.transferir(f"cenario-{numero}")
            esperar(lambda: c.inspecionar(agencia)["RestartCount"] >= 1)
            esperar(lambda: c.concluida(f"cenario-{numero}", decisao))
            c.mostrar(nome, {"http": r.status_code, "decisao": decisao,
                "reiniciosAutomaticos": c.inspecionar(agencia)["RestartCount"], "contas": c.invariante()})
            c.configurar_falha(agencia, "")

        c.configurar_falha(2, "coordenador-antes-de-decidir")
        c.docker("update", "--restart=no", c.id_container(2))
        r = c.transferir("cenario-5", "50.00")
        esperar(lambda: not c.inspecionar(2)["State"]["Running"])
        esperar(lambda: "2PC_BLOQUEADA_AGUARDANDO_COORDENADOR" in c.logs(0))
        esperar(lambda: c.lider((0, 1), 1))
        bloqueada = c.api("GET", 0, f"/contas/{c.ids[0]}").json()
        assert bloqueada["reservado"] == "50.00", bloqueada
        saque = c.api("POST", 0, f"/contas/{c.ids[0]}/sacar", {"valor": bloqueada["saldo"]})
        assert saque.status_code == 422
        c.mostrar("bloqueio", {"conta": bloqueada, "saqueHttp": saque.status_code,
            "saque": saque.json(), "novaLider": 1, "coordenadoraOriginal": 2,
            "observacao": c.compose("ps", "--all")})
        c.env["TX_ID"] = c.prefixo + "-cenario-5"
        bloqueadas = subprocess.run(["node", "agencia/transacoes.js"], cwd=ROOT, env=c.env,
            capture_output=True, text=True, encoding="utf-8")
        assert "PREPARADO" in bloqueadas.stdout and "indisponível" in bloqueadas.stdout
        c.mostrar("transacoes-bloqueadas", {"comando": "node agencia/transacoes.js (filtro TX_ID)", "saida": bloqueadas.stdout})
        c.docker("update", "--restart=on-failure", c.id_container(2))
        c.compose("start", "agencia-2")
        esperar(lambda: c.concluida("cenario-5", "ABORT"))
        c.mostrar("bloqueio-resolvido", {"contas": c.invariante()})
        c.configurar_falha(2, "")

        c.configurar_falha(0, "participante-antes-de-aplicar")
        r = c.transferir("antes-de-aplicar")
        assert r.json()["resultado"] == "COMMIT", r.text
        esperar(lambda: c.inspecionar(0)["RestartCount"] >= 1)
        esperar(lambda: c.concluida("antes-de-aplicar", "COMMIT"))
        c.invariante()
        c.configurar_falha(0, "")

        with ThreadPoolExecutor(max_workers=2) as pool:
            respostas = list(pool.map(lambda nome: c.transferir(nome, "60.00"), ["concorrente-a", "concorrente-b"]))
        assert sorted(r.status_code for r in respostas) == [200, 422], [r.text for r in respostas]
        c.mostrar("concorrencia", {"http": sorted(r.status_code for r in respostas), "contas": c.invariante()})
        saida = subprocess.run(["node", "agencia/transacoes.js"], cwd=ROOT, env=c.env,
                              text=True, capture_output=True, encoding="utf-8", check=True)
        c.mostrar("transacoes-js", {"comando": "node agencia/transacoes.js", "saida": saida.stdout})
        assert "2PC_ABORTO_PRESUMIDO" in c.logs(2)
        assert "2PC_RESOLVIDA_POR_CONSULTA" in c.logs(0) + c.logs(1)
        return c.resultados
    finally:
        c.salvar_logs()
        c.http.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dados", type=Path, default=ROOT / ".local/sprint4" / ("docker-" + time.strftime("%Y%m%d-%H%M%S")))
    args = p.parse_args()
    executar(args.dados)
    print("Cenários Docker aprovados. Volumes preservados.", flush=True)


if __name__ == "__main__":
    main()
