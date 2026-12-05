"""Grava o ensaio nativo do Sprint 4 no formato dos vídeos existentes."""
import argparse
import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from PIL import ImageFont
from playwright.sync_api import sync_playwright

from scripts.gravar_apresentacao import Filme, NavegadorGravado, entrar_web, consultar_web
from scripts.ambiente_apresentacao import ROOT
from scripts.verificar_sprint4 import executar


class FilmeSprint4(Filme):
    def font(self, size, mono=False, bold=False):
        if os.name == "nt":
            nome = ("consolab" if bold else "consola") if mono else ("segoeuib" if bold else "segoeui")
            return ImageFont.truetype(str(Path(os.environ["WINDIR"]) / "Fonts" / f"{nome}.ttf"), size)
        return super().font(size, mono, bold)


CENAS = {
    "localstack-saude": ("Nuvem local com LocalStack Hobby", "SNS, SQS, Lambda, S3, DynamoDB e API Gateway estão disponíveis no emulador local, sem usar a AWS real.",
        "localstack/init.py", "def main"),
    "comprovante-s3-dynamo": ("Comprovante gerado por evento", "A decisão saiu pela outbox, passou pelo SNS e SQS e acionou a Lambda. O comprovante está no S3 e no DynamoDB.",
        "serverless/gerar-comprovante/handler.py", "def gravar"),
    "api-comprovante": ("Segunda Lambda: consulta por txId", "O API Gateway chama a função consultar-comprovante. A API retorna o comprovante e responde 404 para um identificador ausente.",
        "serverless/consultar-comprovante/handler.py", "def handler"),
    "idempotencia-comprovante": ("Reentrega e falha parcial", "No runtime real da Lambda, uma duplicata preservou o objeto e o índice. O item inválido foi devolvido em batchItemFailures.",
        "serverless/gerar-comprovante/handler.py", "def handler"),
    "outbox-recuperada": ("Outbox entrega após a nuvem voltar", "A publicação pendente foi retomada automaticamente. A transferência feita sem nuvem ganhou seu comprovante quando o LocalStack voltou.",
        "agencia/app/services/eventos_nuvem.py", "async def entregar"),
    "compose-up": ("Agências em containers Docker", "O Compose iniciou RabbitMQ e as três agências com volumes independentes. Os quatro serviços passaram nos healthchecks.",
                   "docker-compose.yml", "services:"),
    "persistencia-volume": ("Volumes preservam saldo", "docker compose restart reiniciou a Agência 0. O saldo de R$ 90,00 e as contas permaneceram no volume.",
                   "agencia/app/services/armazenamento.py", "def gravar_atomico"),
    "concorrencia": ("Duas transferências disputam o saldo", "Os pedidos simultâneos respeitaram as reservas: um COMMIT e um ABORT. A soma dos saldos permaneceu constante.",
                   "agencia/app/services/participante.py", "async def preparar"),
    "bloqueio-resolvido": ("A coordenadora original resolve a dúvida", "Mesmo com outra líder eleita, a transação aguardou a coordenadora original voltar. ABORT liberou as reservas.",
                   "agencia/app/services/coordenador.py", "def recuperar"),
    "transacoes-bloqueadas": ("Observabilidade durante o bloqueio", "O script mostra participantes PREPARADOS e a coordenadora indisponível. Eles não podem decidir sozinhos.",
                   "agencia/transacoes.js", "const base"),
    "2pc-commit": ("Transferência COMMIT", "A líder obteve os dois votos SIM, gravou COMMIT e entregou a decisão. Débito e crédito foram confirmados.",
                   "agencia/app/services/coordenador.py", "async def coordenar"),
    "persistencia-processo": ("Saldo preservado após reinício", "O processo da Agência 0 foi encerrado e iniciado. O arquivo durável preservou a conta e o saldo de R$ 90,00.",
                             "agencia/app/services/armazenamento.py", "def gravar_atomico"),
    "token-interno-401": ("Proteção das rotas internas", "A consulta sem o token interno recebe 401. Com o segredo compartilhado, a mesma rota responde normalmente.",
                         "agencia/app/auth.py", "def autenticacao_interna"),
    "2pc-abort": ("Saldo insuficiente resulta em ABORT", "Um voto NAO abortou a transferência. A origem preservou o saldo e liberou a reserva.",
                  "agencia/app/services/participante.py", "async def preparar"),
    "participante-fora-do-ar": ("Participante indisponível", "A agência de destino estava parada. O timeout contou como NAO. Depois do retorno, a decisão ABORT chegou a todos.",
                               "agencia/app/services/coordenador.py", "async def _votar"),
    "falha-participante": ("Queda depois do voto durável", "O participante caiu após reservar e persistir SIM. Ao reiniciar, resolveu a dúvida e liberou a reserva após ABORT.",
                          "agencia/app/services/participante.py", "async def resolver"),
    "falha-coordenador": ("Aborto presumido na recuperação", "A coordenadora caiu antes de decidir. Ao recuperar PREPARANDO, gravou ABORT e os participantes liberaram as reservas.",
                         "agencia/app/services/coordenador.py", "def recuperar"),
    "commit-apos-queda": ("COMMIT sobrevive à queda", "A resposta ao cliente foi interrompida, mas COMMIT já estava no disco. A coordenadora voltou e completou a transferência.",
                         "agencia/app/services/coordenador.py", "async def _entregar"),
    "bloqueio": ("O bloqueio do 2PC", "A coordenadora permanece parada. A reserva de R$ 50,00 fica indisponível e um saque que a gastaria recebe 422.",
                 "agencia/app/services/participante.py", "async def resolver"),
    "nuvem-fora-do-ar": ("Transferência com endpoint de nuvem inacessível", "O 2PC concluiu com o endpoint local de nuvem indisponível. A outbox mantém a notificação para uma tentativa posterior.",
                        "agencia/app/services/eventos_nuvem.py", "async def entregar"),
    "transacoes-js": ("Observando o estado das transações", "O script consulta as três agências. As transações recuperadas estão concluídas, com decisões duráveis.",
                      "agencia/transacoes.js", "const base"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium")
    parser.add_argument("--docker", action="store_true", help="Grava o ensaio real com Docker Compose")
    parser.add_argument("--nuvem", action="store_true", help="Grava a integração real com LocalStack")
    parser.add_argument("--saida", type=Path, default=ROOT / ".local/sprint4/video")
    args = parser.parse_args()
    args.docker = args.docker or args.nuvem
    if shutil.which("ffmpeg") is None:
        import imageio_ffmpeg
        ferramentas = ROOT / ".local/ferramentas"
        ferramentas.mkdir(parents=True, exist_ok=True)
        ffmpeg = ferramentas / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        if not ffmpeg.exists():
            shutil.copyfile(imageio_ffmpeg.get_ffmpeg_exe(), ffmpeg)
            ffmpeg.chmod(0o755)
        os.environ["PATH"] = str(ferramentas) + os.pathsep + os.environ["PATH"]
    filme = FilmeSprint4(args.saida)
    executar_ensaio = executar
    terminal = None
    if args.docker:
        from scripts.verificar_docker_sprint4 import executar as executar_ensaio
        from scripts.evidencia_terminal_sprint4 import iniciar, capturar
        terminal = iniciar()
        if args.nuvem:
            from scripts.verificar_nuvem_sprint4 import executar as executar_ensaio
    filme.sprint, filme.codigo = 4, ROOT
    evidencias = ROOT / "evidencias/sprint4" / ("nuvem" if args.nuvem else "docker" if args.docker else "nativo")
    evidencias.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = NavegadorGravado(pw.chromium.launch(executable_path=args.chromium, headless=True), filme)
        app = browser.new_page(viewport={"width": 1280, "height": 700}, locale="pt-BR")
        inspecao = browser.new_page(viewport={"width": 1280, "height": 700}, locale="pt-BR")
        abriu = False

        def observar(nome, cluster, dados):
            nonlocal abriu
            if not abriu:
                registro_app = filme.paginas[app]
                registro_app["ultimo"] = time.monotonic() - registro_app["inicio"]
                entrar_web(app)
                consultar_web(app, cluster.ids[0] if args.docker else 0)
                app.wait_for_timeout(500)
                filme.tela(app, "Sprint 4 · aplicação e protocolo",
                    ("Execução real em Docker: três agências, RabbitMQ, estado durável e supervisão automática." if args.docker else
                     "Ensaio com três processos Python locais e RabbitMQ. Containers e LocalStack aguardam a preparação do ambiente."),
                    "agencia/app/controllers/transferencias_controller.py", "async def transferir")
                abriu = True
            titulo, legenda, arquivo, busca = CENAS[nome]
            if args.docker:
                capturar(nome, cluster, dados)
            data = subprocess.check_output(
                ["powershell.exe", "-NoProfile", "-Command", "Get-Date -Format 'dd/MM/yyyy HH:mm:ss'"],
                text=True,
            ).strip() if os.name == "nt" else time.strftime("%d/%m/%Y %H:%M:%S")
            if nome == "transacoes-js" and not args.docker:
                resultado = subprocess.run(["node", str(ROOT / "agencia/transacoes.js")],
                    env={**os.environ, "TOKEN_INTERNO": cluster.env["TOKEN_INTERNO"]},
                    capture_output=True, encoding="utf-8", check=True)
                conteudo = resultado.stdout
            else:
                conteudo = json.dumps(dados, ensure_ascii=False, indent=2)
            resumo = conteudo[:5200]
            registro = filme.paginas[inspecao]
            registro["ultimo"] = time.monotonic() - registro["inicio"]
            inspecao.set_content(
                "<html lang='pt-BR'><meta charset='utf-8'><style>"
                "body{background:#f0f6f4;color:#173b36;font:21px Segoe UI,Arial;padding:20px}"
                "h1{font-size:27px;margin:0 0 12px}p{font-size:17px}"
                "pre{font:18px/1.4 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}"
                "</style><h1>ICEIBank · " + html.escape(titulo) + "</h1>"
                + ("<p>Validação Docker Compose · containers e volumes reais</p>" if args.docker else
                 "<p>Validação nativa · processos locais · sem containers</p>")
                + "<pre>PowerShell &gt; Get-Date\n" + html.escape(data) + "</pre>"
                "<pre>" + html.escape(resumo) + "</pre></html>"
            )
            # A rolagem apresenta os resultados da consulta efetuada nesta execução.
            inspecao.wait_for_timeout(650)
            inspecao.mouse.wheel(0, 300)
            inspecao.wait_for_timeout(850)
            inspecao.mouse.wheel(0, -300)
            inspecao.screenshot(path=str(evidencias / f"{nome}.png"), full_page=True)
            (evidencias / f"{nome}.txt").write_text(
                f"Get-Date\n{data}\n" + conteudo, encoding="utf-8",
            )
            filme.tela(inspecao, titulo, legenda, arquivo, busca)

        try:
            executar_ensaio(filme.saida / "execucao", observar)
        finally:
            browser.close()
            if terminal:
                subprocess.run(["taskkill", "/PID", str(terminal.pid), "/T", "/F"], capture_output=True)
                terminal.wait(timeout=10)
    filme.exportar()
    destino = ROOT / "videos" / ("ICEIBank-sprint-4-nuvem-0.5x.mp4" if args.nuvem else
                                  "ICEIBank-sprint-4-docker-0.5x.mp4" if args.docker else
                                  "ICEIBank-sprint-4-nativo-0.5x.mp4")
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(filme.saida / "ICEIBank-3-sprints.mp4"),
        "-vf", "setpts=2*PTS", "-r", "15", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "22", "-threads", "2", "-an", "-movflags", "+faststart", str(destino),
    ], check=True)
    shutil.copyfile(filme.saida / "execucao" / ("resultados.json" if args.docker else "cenarios.json"), evidencias / "cenarios.json")
    print(f"Vídeo nativo pronto: {destino}", flush=True)


if __name__ == "__main__":
    main()
