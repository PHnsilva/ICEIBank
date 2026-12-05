"""Acrescenta segredos locais ausentes sem substituir o .env existente."""
from pathlib import Path
import secrets
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def main():
    caminho = ROOT / ".env"
    if not caminho.exists():
        from scripts.configurar_demo import destino
    atual = dotenv_values(caminho)
    novos = []
    for chave in ("TOKEN_INTERNO", "RABBITMQ_PASSWORD"):
        if not atual.get(chave):
            novos.append(f"{chave}={secrets.token_urlsafe(40)}")
    if not atual.get("AWS_ENDPOINT_URL"):
        novos.append("AWS_ENDPOINT_URL=http://127.0.0.1:4566")
    if novos:
        with caminho.open("a", encoding="utf-8") as arquivo:
            arquivo.write("\n" + "\n".join(novos) + "\n")
    print("Configuração local pronta. Segredos existentes preservados.")


if __name__ == "__main__":
    main()
