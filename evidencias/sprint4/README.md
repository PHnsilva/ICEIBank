# Evidências do Sprint 4

A revisão de **06/12/2026** está em [auditoria-20261206/](auditoria-20261206/),
com 120 testes Python em cada ambiente (Windows e Compose), cinco testes
Flutter, novos ensaios Docker/nuvem/RabbitMQ e trechos de log por cenário.
Veja a [matriz dos 20 pontos possíveis](../../docs/AUDITORIA-SPRINT4.md).
Os registros de 04/12 abaixo foram preservados como evidência histórica.

Validação integrada realizada em **04/12/2026**, com Docker Desktop/WSL 2,
três agências Python, RabbitMQ e LocalStack Hobby. As capturas da raiz são
imagens reais do console PowerShell do ensaio, com Get-Date visível. As
consultas e os logs vêm das instâncias executadas; nenhuma imagem representa
um serviço simulado por um dublê de teste.

O roteiro anuncia 12 prints, mas enumera **13**. Todos estão disponíveis:

| Evidência | Verificação |
| --- | --- |
| [compose-up.png](compose-up.png) | Três agências e RabbitMQ saudáveis no Compose. |
| [persistencia-volume.png](persistencia-volume.png) | docker compose restart manteve conta e saldo no volume. |
| [token-interno-401.png](token-interno-401.png) | Rota interna sem token: 401. Consulta Bully continua pública. |
| [2pc-commit.png](2pc-commit.png) | Votos SIM, COMMIT durável e aplicação nas duas agências. |
| [2pc-abort.png](2pc-abort.png) | Saldo insuficiente: ABORT, sem alteração residual. |
| [falha-participante.png](falha-participante.png) | Queda após voto e reinício automático com liberação da reserva. |
| [falha-coordenador.png](falha-coordenador.png) | Queda antes da decisão e aborto presumido na recuperação. |
| [bloqueio.png](bloqueio.png) | Reserva R$ 50,00, disponível R$ 30,00 e saque recusado com 422. |
| [transacoes-js.png](transacoes-js.png) | Script consultando as três agências após resolução. |
| [localstack-saude.png](localstack-saude.png) | SNS, SQS, Lambda, S3, DynamoDB e API Gateway disponíveis. |
| [comprovante-s3-dynamo.png](comprovante-s3-dynamo.png) | Comprovante produzido pela Lambda a partir do evento da transferência. |
| [api-comprovante.png](api-comprovante.png) | Segunda Lambda pela API: 200 para existente e 404 para ausente. |
| [nuvem-fora-do-ar.png](nuvem-fora-do-ar.png) | LocalStack realmente parado; transferência COMMIT e outbox pendente. |

## Verificações adicionais

- [Transações durante o bloqueio](transacoes-bloqueadas.png): participantes
  PREPARADOS, coordenadora fora do ar e nova líder eleita.
- [Bloqueio resolvido](bloqueio-resolvido.png): a coordenadora original retorna
  e libera as reservas por ABORT.
- [COMMIT após queda](commit-apos-queda.png): cliente recebe 503, mas a decisão
  persistida completa a transferência após reinício.
- [Concorrência](concorrencia.png): dois débitos de R$ 60,00 disputam o saldo;
  somente um conclui.
- [Idempotência e falha parcial](idempotencia-comprovante.png): a Lambda real
  preserva S3/DynamoDB na duplicata e devolve apenas o item inválido.
- [Outbox recuperada](outbox-recuperada.png): a publicação pendente gera um
  comprovante consultável após o retorno e a preparação da nuvem.
- [Clientes](clientes-docker/): frontend web e Flutter Web em viewport de
  celular, usando os containers reais.

As contas de cada ensaio são próprias e identificadas nos JSON. Nos cinco
cenários de falha, a soma das quatro contas foi **R$ 400,00**. Depois da
estabilização todas as reservas eram zero. No cenário 5 o bloqueio foi
preservado de propósito até a coordenadora original retornar.

A verificação final de todas as agências encontrou 40 coordenações concluídas,
zero reservas, zero publicações pendentes e 40 comprovantes no S3.
Os detalhes estão em [estado-final.json](estado-final.json). A reconstrução
idempotente conferiu as 40 decisões e não precisou reenviar eventos na segunda
execução. Os testes JWT e RabbitMQ estão em mensageria-docker/.

## Registros e reprodução

- [Docker: resultados](docker/cenarios.json) e logs eventos-agencia-*.jsonl.
- [LocalStack: resultados](nuvem/cenarios.json) e logs da mesma pasta.
- [Guia e comandos](../../docs/Sprint4.md).
- [Vídeo completo](../../videos/ICEIBank-sprint-4-0.5x.mp4), com código e legendas,
  no formato das sprints anteriores.

Os diretórios nativo/, revalidacao/ e regressao/ preservam os ensaios anteriores.
Eles não substituem a validação Docker/LocalStack desta entrega.

## Limites didáticos

O bloqueio do 2PC, o reinício do relógio vetorial e a recuperação pela
coordenadora original são comportamentos previstos no roteiro. Não são
pendências de implementação. Leituras feitas separadamente em duas agências
durante a entrega não constituem uma fotografia distribuída atômica.

O Flutter foi exercitado como Flutter Web em tela de celular. A gravação não
representa um emulador Android. Os testes serverless de contrato continuam
presentes, complementados pela execução integrada no LocalStack.
