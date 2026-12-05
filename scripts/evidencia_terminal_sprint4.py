"""Captura o console PowerShell do próprio ensaio, sem simular sua imagem."""
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
ESTADO = ROOT / ".local/sprint4/terminal-estado.txt"
TITULO = "ICEIBank - Evidencias Sprint 4 - " + uuid4().hex[:8]


def iniciar():
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text("Preparando validacao Docker...", encoding="utf-8")
    comando = [
        "conhost.exe", "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", str(ROOT / "scripts/mostrar_evidencia_sprint4.ps1"), "-Estado", str(ESTADO), "-Titulo", TITULO,
    ]
    startup = subprocess.STARTUPINFO()
    startup.dwFlags = subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 1
    return subprocess.Popen(comando, cwd=ROOT, startupinfo=startup,
                            creationflags=subprocess.CREATE_NEW_CONSOLE)


def capturar(nome, cluster, dados, ffmpeg="ffmpeg"):
    linhas = [f"Cenario: {nome}", ""]
    if "comando" in dados:
        linhas += ["Comando executado: " + dados["comando"], dados["saida"]]
    else:
        for chave, valor in dados.items():
            if chave in {"contas", "aposDockerComposeRestart"}:
                linhas += ["Contas verificadas depois da estabilizacao:", "Conta       Saldo      Reservado   Disponivel"]
                for id, conta in valor.items():
                    linhas += [f'{id:<11} {conta["saldo"]:<10} {conta["reservado"]:<11} {conta["disponivel"]}']
            elif isinstance(valor, (dict, list)):
                linhas += [chave + ": " + json.dumps(valor, ensure_ascii=False)]
            else:
                linhas += [f"{chave}: {valor}"]
        if hasattr(cluster, "logs"):
            eventos = []
            for agencia in range(3):
                try:
                    eventos += [json.loads(l) for l in cluster.logs(agencia).splitlines()]
                except Exception:
                    continue
            eventos = [e for e in eventos if str(e.get("detalhes", {}).get("txId", "")).startswith(cluster.prefixo)]
            eventos.sort(key=lambda e: e["horaParede"])
            linhas += ["", "Trechos reais do log vetorial:"]
            for e in eventos[-6:]:
                linhas += [f'{e["agencia"]} {e["tipo"]} vetor={e["timestampVetorial"]}']
    ESTADO.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    time.sleep(.65)
    destino = ROOT / "evidencias/sprint4" / f"{nome}.png"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "gdigrab",
        "-i", "title=" + TITULO, "-frames:v", "1", str(destino)], check=True)
