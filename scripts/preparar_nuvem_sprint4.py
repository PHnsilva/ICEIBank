"""Prepara o Compose e a nuvem local, inclusive após reset do emulador Hobby."""
import json
import os
from pathlib import Path
import subprocess
import time

from dotenv import dotenv_values, set_key
import httpx

from scripts.ambiente_apresentacao import ROOT
from scripts.configurar_sprint4 import main as configurar
from scripts.empacotar_serverless import main as empacotar
from scripts.reconstruir_comprovantes import reconstruir


def main():
    configurar()
    empacotar()
    config = dotenv_values(ROOT / ".env")
    if not config.get("LOCALSTACK_AUTH_TOKEN"):
        raise ValueError("Configure LOCALSTACK_AUTH_TOKEN no .env local com o token Hobby.")
    env = {**os.environ, **{k: v for k, v in config.items() if v is not None}, "COMPOSE_PROGRESS": "plain"}
    def compose(*args):
        r = subprocess.run(["docker", "compose", *args], cwd=ROOT, env=env,
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            raise RuntimeError(r.stderr[-2000:])
        return r.stdout
    compose("--profile", "nuvem", "up", "-d", "--build")
    with httpx.Client(timeout=3, trust_env=False) as http:
        limite = time.monotonic() + 90
        while True:
            try:
                if http.get("http://127.0.0.1:4566/_localstack/health").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() >= limite:
                raise TimeoutError("LocalStack não iniciou no prazo.")
            time.sleep(.5)
    saida = compose("--profile", "nuvem", "exec", "-T", "localstack", "sh", "/scripts/init.sh")
    campos = dict(l.split("=", 1) for l in saida.splitlines() if "=" in l)
    arn = campos["SNS_TOPIC_ARN"]
    set_key(str(ROOT / ".env"), "SNS_TOPIC_ARN", arn)
    env["SNS_TOPIC_ARN"] = arn
    compose("up", "-d", "--no-deps", "agencia-0", "agencia-1", "agencia-2")
    with httpx.Client(timeout=3, trust_env=False) as http:
        for agencia in range(3):
            limite = time.monotonic() + 45
            while True:
                try:
                    if http.get(f"http://127.0.0.1:{4078+agencia}/saude").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if time.monotonic() >= limite:
                    raise TimeoutError("Agência não iniciou no prazo.")
                time.sleep(.3)
    resultado = {**campos, "reconstrucao": reconstruir()}
    destino = ROOT / ".local/sprint4/nuvem-configurada.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
