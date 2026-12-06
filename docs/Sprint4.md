# Sprint 4 — execução e validação

Entrega validada em 04/12/2026 com Docker Desktop 4.101.0, Docker Engine
29.10.1, Compose 5.8.1, WSL 2.7.11 e LocalStack Hobby. Backend Python/FastAPI,
três agências e RabbitMQ em containers, com volumes independentes.

![Implantacao implementada](diagramas/implantacao-sprint4.png)

Diagrama atualizado pela ferramenta local Nodiagranm 0.2.0; o JSON editavel esta
na mesma pasta. Representa a implantacao local validada, sem AWS real.

## Preparação e execução no Windows

Instale as dependências de requirements-demo.txt em Python 3.12 e tenha Docker
Desktop com WSL 2 iniciado. O plano Hobby do LocalStack é gratuito para uso
acadêmico não comercial; configure seu token somente no .env ignorado pelo Git.
Não é necessário usar uma conta AWS real.

Execute na raiz do repositório:

```powershell
python -m scripts.configurar_sprint4
python -m scripts.preparar_nuvem_sprint4
docker compose --profile nuvem ps
```

O preparador preserva segredos existentes, empacota as duas funções, sobe os
containers, cria os recursos e configura SNS_TOPIC_ARN. Também reconstrói
comprovantes ausentes a partir das decisões duráveis, sem movimentar saldos.
Pode ser executado novamente após reiniciar o emulador. O Hobby não oferece
a mesma garantia de persistência dos serviços AWS reais.

Abra http://localhost:4078. As demais agências usam 4079 e 4080.
O login acadêmico gerado pelo configurador inicial é aluno / iceibank-sprint1;
uma configuração já existente é preservada. O preparador informa a URL da
API de comprovantes, à qual se acrescenta o txId.

Sem nuvem, `docker compose up -d --build` inicia apenas o banco e o RabbitMQ.
Transferências continuam funcionando e as notificações ficam na outbox.

## Protocolo e persistência

A líder Bully coordena as transferências. Cada participante grava a promessa
antes de responder SIM; o débito reserva fundos e o saque respeita disponível.
A coordenadora persiste COMMIT somente com todos SIM, antes de comunicar.
Timeout ou voto NAO causa ABORT. Snapshot temporário, flush, fsync e os.replace
protegem contas, reservas, decisões e identificadores já aplicados.

As operações compartilham um lock de estado. Chamadas HTTP ocorrem fora desse
lock. Repetições não reaplicam o dinheiro; pedidos incompatíveis com o mesmo
txId recebem conflito. Decisões internas informam a coordenadora original.

Na recuperação, PREPARANDO sem decisão vira ABORT. Decisões persistidas são
reentregues. Participantes em dúvida consultam a coordenadora original, mesmo
que outra agência tenha assumido a liderança.

- HTTP 200, COMMIT e concluida: participantes confirmados.
- COMMIT e pendente: decisão durável ainda em entrega.
- HTTP 422, ABORT: operação recusada, reservas liberadas após entrega.
- HTTP 503 com txId: resultado incerto; consulte GET /transferencias/{txId}
  com JWT ou a API de comprovantes antes de repetir.

A deduplicação do pedido pertence à coordenadora original. A líder nova não
migra seus arquivos. O bloqueio do 2PC e a ausência de leitura distribuída
atômica são limites previstos no exercício. A soma é verificada após
estabilização. O relógio vetorial reinicia; versaoAgencia protege bases offline
de instâncias antigas.

JWT protege as rotas bancárias. Rotas internas exigem x-token-interno;
GET /bully/lider e GET /saude continuam públicos. Portas são publicadas somente
no loopback. Segredos não são incluídos na imagem nem no repositório.

## Nuvem e funcionalidade adicional

A outbox é gravada junto da decisão e publica em tarefa separada, com timeout
curto. SNS entrega à SQS, que aciona gerar-comprovante. S3 usa escrita condicional;
DynamoDB usa attribute_not_exists e confere o hash em duplicatas.
ReportBatchItemFailures permite devolver apenas mensagens inválidas.

A segunda Lambda consultar-comprovante é exposta pelo API Gateway: 200 para
existente, 404 para ausente. A fila tem uma DLQ configurada.

O teste parou o LocalStack de verdade: COMMIT concluiu, a publicação permaneceu
pendente e gerou comprovante após o retorno. Uma reentrega ao runtime real da
Lambda preservou objeto/índice e devolveu somente o item inválido.

Após um reset do emulador, `python -m scripts.reconstruir_comprovantes` refaz
apenas a projeção ausente usando SNS e as decisões duráveis das agências.
O preparador já inclui essa etapa. Divergências de conteúdo são recusadas.

## Testes, evidências e vídeo

```powershell
python -m pytest agencia/tests -q
python -m scripts.verificar_docker_sprint4
python -m scripts.verificar_nuvem_sprint4
python -m scripts.verificar_mensageria_docker_sprint4
```

Os ensaios criam contas próprias e preservam os volumes para inspeção.
Executam os cinco cenários, queda antes de aplicar, concorrência, recuperação,
JWT e crédito legado RabbitMQ duplicado. O teste legado verifica o consumidor;
as transferências públicas seguem exclusivamente pelo 2PC.

`node agencia/transacoes.js` exige TOKEN_INTERNO no ambiente. TX_ID é um filtro
opcional para observar uma transação durante e após o bloqueio.

Flutter analyze e seus cinco testes passaram. O Flutter Web compilado foi
exercitado contra os containers: fluxo bancário, 422, failover automático,
fila offline, reconexão e conflito 409. A gravação usa viewport de celular;
não representa um emulador Android.

Para gravar novamente, instale Chromium do Playwright e disponibilize FFmpeg
ou imageio-ffmpeg. As fontes são Segoe UI/Consolas no Windows.

```powershell
python -m scripts.gravar_sprint4 --docker --saida .local/sprint4/video-docker-novo
python -m scripts.gravar_sprint4 --nuvem --saida .local/sprint4/video-nuvem-novo
python -m scripts.verificar_clientes_docker_sprint4 --saida .local/sprint4/video-clientes-novo
```

O teste de clientes exige o Flutter Web servido em 127.0.0.1:8080, compilado
com --dart-define=ICEIBANK_HOST=127.0.0.1 e --no-web-resources-cdn.
Os três segmentos estão reunidos em videos/ICEIBank-sprint-4-0.5x.mp4:
1920×1080, 0,5×, código ao lado, legendas e sem áudio.

O [índice das evidências](../evidencias/sprint4/README.md) inclui os **13**
prints enumerados pelo roteiro, que os anuncia como 12. O
[aceite](ACEITE-SPRINT4.md) relaciona requisitos, código e validações.
RESPOSTAS.md registra as questões, os cenários e a declaração de uso de IA.

## Fontes oficiais

- [Docker Desktop e instalação](https://docs.docker.com/desktop/setup/install/windows-install/)
- [LocalStack Hobby e preços](https://www.localstack.cloud/pricing)
- [Lambda e falhas parciais SQS](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html)
- [Lambda no LocalStack](https://docs.localstack.cloud/aws/services/lambda/)
