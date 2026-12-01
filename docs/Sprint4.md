# Sprint 4 · transações distribuídas e nuvem local

A implementação evolui o backend Python e preserva os clientes web e Flutter.
As transferências públicas são coordenadas pela líder Bully. O estado de cada
agência contém contas, reservas, participações, coordenações, decisões e
identificadores de sincronização já aplicados.

## Preparação deste computador Windows

WSL e Plataforma de Máquina Virtual foram habilitados com aprovação de
administrador e pediram reinicialização. A virtualização do processador ainda
está desativada no firmware da ASUS PRIME H510M-A.

Ao reiniciar, entre com Delete, pressione F7 e abra Advanced → CPU Configuration.
Ative Intel (VMX) Virtualization Technology e salve com F10.
[Orientação oficial ASUS](https://www.asus.com/global/support/faq/1045141/)

Depois do retorno, confirme a virtualização ativa no Gerenciador de Tarefas e
instale/configure Docker Desktop com backend WSL 2. A execução em containers,
o LocalStack e as capturas correspondentes só podem ser validados depois
dessa preparação. O computador não foi reiniciado automaticamente.

## Executar com Docker

Requisitos externos são Docker Desktop com virtualização ativa e, para a nuvem,
uma conta LocalStack com token Hobby. O uso educacional não comercial pode usar
o plano gratuito. O código usa apenas endpoints locais e credenciais AWS fictícias.
Nenhuma implantação na AWS real integra esta entrega.

1. Instale as dependências Python conforme o README. Prepare o arquivo local
   com `python -m scripts.configurar_sprint4`. O comando preserva valores existentes.
2. Execute `docker compose up -d --build`. RabbitMQ inicia antes das agências.
   O healthcheck usa `GET /saude` e cada agência tem seu próprio volume.
3. Abra `http://localhost:4078`. As outras agências permanecem nas portas
   4079 e 4080 no host, inclusive para o Flutter existente. Dentro da rede
   Docker elas usam os hosts agencia-0 a agencia-2 e as portas 4000 a 4002.
4. Use o login acadêmico configurado no .env. Os contratos de conta preservam
   `id`, `nomeAluno` e valores monetários em strings. A consulta acrescenta
   `reservado` e `disponivel`.
5. `docker compose restart agencia-0` mantém as contas. A remoção explícita dos
   volumes apaga o estado. Cada volume deve ter um único processo escritor.

JWT protege as rotas bancárias. As rotas de preparação, decisão, status,
observação e anúncios Bully exigem `x-token-interno`. A consulta da líder é
pública. Os segredos estão apenas no .env local.

## Protocolo e resposta ao cliente

A fase PREPARANDO persiste o pedido antes de enviar as duas operações.
O débito vota SIM reservando fundos. O crédito vota SIM apenas se sua conta
existe. A promessa é gravada antes da resposta. Um saque respeita o disponível.
A chave da participação inclui transação e tipo, permitindo débito e crédito
na mesma agência.

A coordenadora grava COMMIT somente com dois votos SIM. Falha de rede,
resposta inválida e timeout contam como NAO. A decisão fica durável antes de
ser enviada. As confirmações também são persistidas e reentregas são periódicas.
Após uma queda, PREPARANDO vira ABORT antes de aceitar pedidos. Participantes
preparados consultam sua coordenadora original, inclusive após outra agência
se tornar líder.

Uma decisão antecipada ABORT deixa um registro que rejeita uma preparação
atrasada. Reutilizar o identificador com outro valor, conta ou coordenador gera
conflito. As rotas aceitam `txId` opcional no pedido público para permitir
consulta e repetição do mesmo pedido na coordenadora original. As decisões
entre agências informam coordenador; um participante recusa a decisão de
outra agência para uma promessa já vinculada à coordenadora original.
A deduplicação do pedido é local à coordenadora. Depois de failover, consulte
o txId e aguarde a original antes de repetir: a nova líder não migra seu estado.

- HTTP 200 com COMMIT e status concluida confirma os participantes.
- COMMIT com status pendente significa decisão durável aguardando entrega.
- HTTP 422 com ABORT preserva os saldos e libera as reservas.
- HTTP 503 deixa o resultado em aberto e inclui txId. Consulte
  `GET /transferencias/{txId}`, com JWT, antes de repetir.

O 2PC pode bloquear enquanto a coordenadora original está indisponível.
O Bully decide quem inicia novas transações e não transfere os arquivos da
coordenadora antiga. A soma dos saldos é verificada depois da estabilização.
Durante a entrega de COMMIT, consultas independentes podem observar o débito
antes do crédito. O roteiro não implementa uma leitura distribuída atômica.

## Cenários e observabilidade

`python -m scripts.verificar_sprint4` executa processos Python reais, com
RabbitMQ real, em pasta descartável. Injeta saídas abruptas, reinicia os
processos com seus arquivos e valida os cinco cenários. Também verifica
concorrência, idempotência e endpoint de nuvem inacessível.

Esse ensaio nativo complementa a execução Docker. A supervisão e os volumes
do Compose precisam ser observados no Docker. As variáveis FALHA_2PC_0 a
FALHA_2PC_2 selecionam os pontos do roteiro. A falha dispara uma vez por
marcador no volume. Para observar o bloqueio, mantenha a coordenadora parada
e consulte a reserva antes de reiniciá-la.

`node agencia/transacoes.js` consulta o estado das três agências com
TOKEN_INTERNO definido no ambiente. Os logs usam o vetor do Sprint 2.
O vetor reinicia com o processo. `versaoAgencia` impede aceitar uma base
offline antiga como se fosse da instância nova.

## LocalStack e comprovantes

1. Defina LOCALSTACK_AUTH_TOKEN no .env com o token da sua conta Hobby.
2. Execute `python -m scripts.empacotar_serverless`.
3. Execute `docker compose --profile nuvem up -d`.
4. Execute `docker compose exec localstack sh /scripts/init.sh`. A inicialização
   cria tópico SNS, fila SQS com DLQ, duas Lambdas Python, bucket S3, tabela
   DynamoDB e API Gateway.
5. Copie o SNS_TOPIC_ARN mostrado para o .env e recrie as agências com
   `docker compose up -d`.
6. Faça uma transferência e use a URL API_COMPROVANTES retornada pelo
   inicializador, seguida do txId. Um identificador ausente retorna 404.
7. Pare apenas LocalStack e confirme que uma transferência continua. Reative
   o serviço, repita a inicialização se necessário e observe o reenvio da outbox.

A função gerar-comprovante processa o envelope SNS entregue por SQS.
O objeto S3 é imutável por txId. O índice DynamoDB usa escrita condicional.
Duplicatas conferem o hash do conteúdo. `batchItemFailures` devolve somente
os identificadores de mensagens que falharam, com ReportBatchItemFailures
ativado no mapeamento.

A funcionalidade adicional é a **outbox durável**. A própria coordenação
decidida funciona como evento pendente de publicação. A marca publicadoNuvem
é salva após a confirmação do SNS. Uma queda nessa janela pode duplicar a
notificação, tratada pela idempotência da Lambda. A publicação roda em tarefa
separada com timeout curto e nunca decide o resultado bancário.

## Testes e vídeo

- `python -m pytest agencia/tests tests/e2e -q`, com RabbitMQ e Chromium disponíveis.
- `flutter analyze` e `flutter test`, na pasta app_mobile.
- `python -m scripts.gravar_sprint4` grava o ensaio nativo no formato dos vídeos
  anteriores, com aplicativo, inspeção do protocolo, código e legendas.
  Usa FFmpeg no PATH ou a versão incluída em imageio-ffmpeg, com as fontes
  do Windows ou DejaVu no Linux.
- O arquivo final é `videos/ICEIBank-sprint-4-nativo-0.5x.mp4`.
  As cenas indicam quando o cenário usa processos locais.

A lista do roteiro menciona 12 prints, mas enumera **13**. A evidência de
nuvem fora do ar também conta. O status de cada requisito e as limitações
observadas estão em evidencias/sprint4/README.md.

## Referências verificadas

O plano Hobby é gratuito para uso não comercial, exige conta e token e
disponibiliza os serviços básicos utilizados neste roteiro. Confira as
condições antes de instalar. [Preços LocalStack](https://www.localstack.cloud/pricing)

A Lambda pode devolver falhas parciais ao SQS com ReportBatchItemFailures.
[Documentação AWS](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html)

A execução das Lambdas no LocalStack usa containers e sua rede precisa
alcançar os serviços emulados. [Documentação LocalStack](https://docs.localstack.cloud/aws/services/lambda/)

Docker Desktop exige virtualização de hardware habilitada para os backends
Linux suportados no Windows. [Documentação Docker](https://docs.docker.com/desktop/setup/install/windows-install/)
