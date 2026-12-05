"""Exercita web e Flutter Web reais contra as agências Docker e grava a regressão."""
import argparse
import json
from pathlib import Path
import subprocess
import time

from playwright.sync_api import sync_playwright, expect

from scripts.ambiente_apresentacao import ROOT
from scripts.gravar_apresentacao import (NavegadorGravado, entrar_web, consultar_web, operar_web,
    mobile_habilitar, mobile_operacao, mobile_preencher, mobile_enviar)
from scripts.gravar_sprint4 import FilmeSprint4
from scripts.verificar_docker_sprint4 import EnsaioDocker, esperar


def executar(saida):
    f = FilmeSprint4(saida)
    f.sprint, f.codigo = 4, ROOT
    c = EnsaioDocker(saida / "execucao")
    capturas = ROOT / "evidencias/sprint4/clientes-docker"
    capturas.mkdir(parents=True, exist_ok=True)
    c.login()
    for id in c.ids:
        r = c.api("POST", id % 3, "/contas",
            {"id": id, "nomeAluno": "Cliente demonstração Sprint 4", "saldoInicial": "100.00"})
        assert r.status_code == 201, r.text
    origem, remota, _, local = c.ids
    def saldo(id):
        return c.api("GET", id % 3, f"/contas/{id}").json()["saldo"]
    def cena(p, nome, titulo, legenda, arquivo, busca, mobile=False):
        p.screenshot(path=str(capturas / (nome + ".png")), full_page=True)
        f.tela(p, titulo, legenda, arquivo, busca, mobile=mobile)
    try:
        with sync_playwright() as pw:
            browser = NavegadorGravado(pw.chromium.launch(headless=True), f)
            p = browser.new_page(viewport={"width": 1280, "height": 700}, locale="pt-BR")
            try:
                entrar_web(p)
                consultar_web(p, origem)
                assert operar_web(p, "depositar", "25.00")["http"] == 200
                assert operar_web(p, "sacar", "10.00")["http"] == 200
                assert operar_web(p, "transferir", "15.00", local)["http"] == 200
                assert operar_web(p, "remota", "20.00", remota)["http"] == 200
                assert saldo(origem) == "80.00" and saldo(remota) == "120.00" and saldo(local) == "115.00"
                cena(p, "web-fluxo", "Frontend web preservado", "Login JWT, consulta, depósito, saque e transferências local e remota passaram contra os containers. A transferência agora usa o 2PC.",
                     "agencia/app/controllers/transferencias_controller.py", "async def transferir")
                r = operar_web(p, "remota", "999.00", remota)
                assert r["http"] == 422 and saldo(origem) == "80.00"
                expect(p.locator("#mensagem")).to_contain_text("HTTP 422")
                cena(p, "web-abort", "ABORT é visível no frontend", "Saldo insuficiente resulta em 422 e mensagem visível. O saldo da origem foi preservado.",
                     "agencia/app/services/coordenador.py", "async def coordenar")
                p.close()

                contexto = browser.new_context(viewport={"width": 420, "height": 800},
                    locale="pt-BR", is_mobile=True, has_touch=True)
                p = contexto.new_page()
                p.goto("http://127.0.0.1:8080")
                p.wait_for_timeout(2500)
                mobile_habilitar(p)
                mobile_preencher(p, "Usuário", c.env["LOGIN_USUARIO"])
                mobile_preencher(p, "Senha", "iceibank-sprint1")
                p.get_by_role("button", name="Entrar", exact=True).click()
                p.get_by_role("textbox", name="Número da conta", exact=True).wait_for()
                mobile_preencher(p, "Número da conta", str(origem))
                p.get_by_role("button", name="Consultar saldo", exact=True).click()
                p.wait_for_timeout(600)
                mobile_operacao(p, "Depositar")
                mobile_preencher(p, "Valor", "5.00")
                mobile_enviar(p, "Depositar")
                assert saldo(origem) == "85.00"
                mobile_operacao(p, "Sacar")
                mobile_preencher(p, "Valor", "5.00")
                mobile_enviar(p, "Sacar")
                assert saldo(origem) == "80.00"
                mobile_operacao(p, "Transferir")
                mobile_preencher(p, "Conta de destino", str(remota))
                mobile_preencher(p, "Valor", "10.00")
                mobile_enviar(p, "Transferir")
                assert saldo(origem) == "70.00" and saldo(remota) == "130.00"
                mobile_preencher(p, "Conta de destino", str(local))
                mobile_preencher(p, "Valor", "10.00")
                mobile_enviar(p, "Transferir")
                assert saldo(origem) == "60.00" and saldo(local) == "125.00"
                cena(p, "flutter-transferencia", "Flutter consome o 2PC", "O app autenticou, consultou saldo, depositou, sacou e transferiu entre contas locais e remotas pela mesma API.",
                     "app_mobile/lib/api.dart", "Future<Json> transferir", True)

                mobile_preencher(p, "Valor", "999.00")
                with p.expect_response(lambda r: r.request.method == "POST" and "/transferencias" in r.url) as resposta:
                    p.get_by_role("button", name="Transferir", exact=True).click()
                assert resposta.value.status == 422 and saldo(origem) == "60.00"
                p.wait_for_timeout(800)
                expect(p.get_by_role("textbox", name="Número da conta", exact=True)).to_be_visible()
                cena(p, "flutter-abort", "Flutter mostra a transferência abortada", "A resposta 422 preservou o saldo e a sessão. O app mostra o erro e o identificador da transação.",
                     "app_mobile/lib/api.dart", "dados['txId']", True)

                c.compose("stop", "agencia-2")
                esperar(lambda: c.lider((0, 1), 1))
                esperar(lambda: "Agência 1 lidera" in p.locator("body").aria_snapshot(), timeout=20)
                cena(p, "flutter-failover", "Liderança atualizada automaticamente", "A Agência 2 foi parada no Docker. O painel Flutter passou a mostrar a Agência 1 sem atualização manual.",
                     "app_mobile/lib/main.dart", "Future<void> atualizarCluster", True)
                c.compose("start", "agencia-2")
                esperar(c.lider)
                esperar(lambda: "Agência 2 lidera" in p.locator("body").aria_snapshot(), timeout=20)

                mobile_operacao(p, "Consultar saldo")
                p.get_by_role("button", name="Consultar saldo", exact=True).click()
                p.wait_for_timeout(600)
                contexto.set_offline(True)
                p.wait_for_timeout(3500)
                mobile_operacao(p, "Depositar")
                mobile_preencher(p, "Valor", "3.00")
                p.get_by_role("button", name="Depositar", exact=True).click()
                p.wait_for_timeout(3600)
                assert saldo(origem) == "60.00"
                assert "Pendente de sincronização" in p.locator("body").aria_snapshot()
                cena(p, "flutter-offline", "Fila offline e saldo provisório", "Sem rede neste cliente, o depósito de R$ 3,00 ficou pendente. O servidor ainda tinha R$ 60,00.",
                     "app_mobile/lib/offline.dart", "Future<void> gravar", True)
                contexto.set_offline(False)
                esperar(lambda: saldo(origem) == "63.00")
                p.wait_for_timeout(1800)
                cena(p, "flutter-sincronizacao", "Reconexão sincroniza sozinha", "A fila foi enviada automaticamente. O depósito virou saldo confirmado de R$ 63,00, sem botão de sincronização.",
                     "app_mobile/lib/main.dart", "Future<void> sincronizarPendentes", True)

                mobile_operacao(p, "Consultar saldo")
                p.get_by_role("button", name="Consultar saldo", exact=True).click()
                p.wait_for_timeout(600)
                contexto.set_offline(True)
                p.wait_for_timeout(3500)
                mobile_operacao(p, "Depositar")
                mobile_preencher(p, "Valor", "4.00")
                p.get_by_role("button", name="Depositar", exact=True).click()
                p.wait_for_timeout(3600)
                r = c.api("POST", 0, f"/contas/{origem}/depositar", {"valor": "1.00"})
                assert r.status_code == 200
                with p.expect_response(lambda r: "/sincronizar" in r.url and r.status == 409, timeout=20000) as conflito:
                    contexto.set_offline(False)
                p.wait_for_timeout(1800)
                assert saldo(origem) == "64.00"
                cena(p, "flutter-conflito", "Conflito 409 continua visível", "Outro cliente alterou a conta durante o período offline. O app retirou a projeção rejeitada e mostrou o saldo real de R$ 64,00.",
                     "app_mobile/lib/offline.dart", "final motivo = status == 409", True)
                c.mostrar("continuidade-clientes", {"web": "fluxo completo e 422", "flutter": "fluxo completo, 422, failover, offline e 409",
                    "conflitoHttp": conflito.value.status, "contaFinal": c.api("GET", 0, f"/contas/{origem}").json()})
            finally:
                browser.close()
        f.exportar()
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(f.saida / "ICEIBank-3-sprints.mp4"), "-vf", "setpts=2*PTS", "-r", "15",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-threads", "2", "-an",
            "-movflags", "+faststart", str(ROOT / "videos/ICEIBank-sprint-4-clientes-0.5x.mp4")], check=True)
        print("Clientes web e Flutter aprovados contra o Docker.", flush=True)
    finally:
        try:
            c.compose("start", "agencia-2")
        finally:
            c.salvar_logs()
            c.http.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saida", type=Path, default=ROOT / ".local/sprint4" / ("clientes-" + time.strftime("%Y%m%d-%H%M%S")))
    executar(parser.parse_args().saida)


if __name__ == "__main__":
    main()
