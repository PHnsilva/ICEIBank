# Aceite do Sprint 4

Roteiro fornecido pelo autor, issue #6 e PR #7. A entrega mantém o backend Python
e acrescenta 2PC, containers, nuvem local e evidências reproduzíveis.

| Requisito do roteiro | Implementação | Validação |
| --- | --- | --- |
| Estado durável e escrita atômica | armazenamento.py e estado_agencia.py | Teste de falha de disco e persistencia-volume.png. |
| Três containers, volumes e reinício | Dockerfile e docker-compose.yml | Compose iniciado sem volumes preexistentes; healthchecks e cenários com RestartCount=1. |
| Rotas internas e Bully público | auth.py e protocolo_controller.py | 401 sem token; /bully/lider público. |
| Participante: reserva, promessa e idempotência | participante.py | Preparação/decisão repetida, disputa de saldo e reinício após SIM. |
| Coordenadora: decisão e recuperação | coordenador.py | Aborto presumido, COMMIT após queda e reentrega. |
| Líder coordena transferências | transferencias_controller.py | Entrada pela Agência 1 e coordenação pela líder 2. |
| Cinco cenários e invariante | verificar_docker_sprint4.py | Resultados e logs em evidencias/sprint4/docker/. |
| Bloqueio intencional | Participante mantém PREPARADO | Reserva de R$ 50,00; saque 422; resolução pela coordenadora original. |
| Observabilidade | agencia/transacoes.js | Capturas antes e depois da recuperação; filtro opcional TX_ID. |
| SNS → SQS → Lambda → S3/DynamoDB | localstack/init.py e gerar-comprovante | Comprovante real conferido nas duas bases. |
| Segunda Lambda pela API | consultar-comprovante e API Gateway | 200 por txId existente, 404 para ausente. |
| Nuvem fora do caminho crítico | eventos_nuvem.py | COMMIT com LocalStack parado; publicação após retorno. |
| Segredos fora do Git | .env ignorado e segredos explícitos no Compose | Token Hobby somente local; nenhum deploy AWS real. |
| Continuidade dos clientes e mensageria | JWT, web, Flutter e consumidor RabbitMQ | Testes Python/Flutter e regressão com serviços reais. |
| Funcionalidade adicional | Outbox durável | Teste de recuperação e outbox-recuperada.png. |
| Treze prints do roteiro | evidencias/sprint4/ | Índice com os treze nomes exigidos. |
| Questões e cenários | RESPOSTAS.md | Seções 5.10, 6.6, 7.4, 8.7, 9.3 e 10.4. |
| Histórico e transparência | Commits incrementais e declaração de IA | Autoria configurada para Pedro Henrique Silva Vargas. |
| Vídeo | videos/ICEIBank-sprint-4-0.5x.mp4 | Navegação, inspeção, código e legendas em 0,5×, sem áudio. |

O PR #7 foi integrado à main. A revisão posterior dos critérios está na
issue #8 e na branch audit/sprint4-criterios, com resultados em
[AUDITORIA-SPRINT4.md](AUDITORIA-SPRINT4.md). Os limites deliberados do exercício estão
documentados no guia; não se pretende transformar o protocolo didático em
um banco de produção.
