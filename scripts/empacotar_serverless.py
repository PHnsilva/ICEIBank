"""Empacota os handlers Python sem dependências externas ao runtime Lambda."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def main():
    build = ROOT / "serverless/build"
    build.mkdir(parents=True, exist_ok=True)
    for nome in ("gerar-comprovante", "consultar-comprovante"):
        with ZipFile(build / f"{nome}.zip", "w", ZIP_DEFLATED) as arquivo:
            arquivo.write(ROOT / f"serverless/{nome}/handler.py", "handler.py")
        print(f"Pacote {nome} criado.")


if __name__ == "__main__":
    main()
