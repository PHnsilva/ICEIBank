# Auditoria da Sprint 4 — 06/12/2026

O PR [#7](https://github.com/PHnsilva/ICEIBank/pull/7) já foi integrado à main
(`0e79e32`). A revisão da [issue #8](https://github.com/PHnsilva/ICEIBank/issues/8)
confrontou código, roteiro fornecido, respostas, histórico e execução real.
Os 18 itens têm implementação e evidência identificadas no
[aceite](ACEITE-SPRINT4.md). A matriz abaixo cobre os 20 pontos possíveis;
a atribuição da nota e a defesa individual cabem ao professor.

| Critério | Peso | Implementação e evidência verificada |
| --- | ---: | --- |
| Persistência e containers | 3 | `armazenamento.py`: temporário, flush, fsync e replace; lock e rollback no estado. Compose com três volumes, restart e healthchecks. Reinício preservou saldo; [capturas](../evidencias/sprint4/README.md). |
| Participante e coordenador 2PC | 4 | `participante.py` reserva antes de SIM e persiste voto/decisão; idempotência e proteção contra decisão invertida. `coordenador.py` grava decisão antes da entrega, COMMIT somente com todos SIM; reentrega e aborto presumido. [Cenários reais](../evidencias/sprint4/auditoria-20261206/docker.json). |
| Recuperação e falhas | 3 | Cinco cenários repetidos, soma R$ 400,00 após estabilização e reservas zero após recuperação; bloqueio provocado, saque 422 e resolução pela coordenadora original. [Logs por cenário](../evidencias/sprint4/auditoria-20261206/falhas.md). |
| Nuvem local e serverless | 4 | SNS/SQS/Lambda/S3/DynamoDB reais no LocalStack, segunda Lambda via API, duplicata sem efeito e falha parcial. COMMIT com nuvem parada; outbox recuperada. [Ensaio](../evidencias/sprint4/auditoria-20261206/nuvem.json) e [comprovantes COMMIT/ABORT](../evidencias/sprint4/auditoria-20261206/casos.json). |
| Segurança e Bully | 1 | Rotas internas exigem token; `/bully/lider` público. Entrada pela agência 1 encaminhada à líder 2. Teste adicional comprova a líder como coordenadora e participante simultaneamente. |
| Observabilidade | 1 | `agencia/transacoes.js` consultado durante bloqueio e após resolução; JSONL vetorial permite seguir txId, voto, decisão e aplicação. Saídas no ensaio Docker. |
| Continuidade | 1 | JWT válido 200; ausente, inválido e expirado 401; RabbitMQ recebeu duplicata e aplicou um crédito. [Ensaio repetido](../evidencias/sprint4/auditoria-20261206/mensageria.json). Cinco testes Flutter passaram novamente. [Regressão visual existente](../evidencias/sprint4/clientes-docker/resultados.json): web e Flutter Web, 422, failover, offline, sincronização e 409. |
| Funcionalidade adicional | 1 | Outbox durável: decisão e evento pendente no mesmo estado; publicação assíncrona e reentrega após retorno da nuvem. Documentada em RESPOSTAS e comprovada no ensaio de nuvem. |
| Commits | 1 | Histórico incremental preservado, com implementação, ensaios, documentação e correções; autoria Pedro Henrique Silva Vargas e datas reais consultáveis no Git. A disciplina ao longo do período é avaliada pelo professor. |
| Respostas | 1 | [RESPOSTAS.md](../RESPOSTAS.md): 5.10, 6.6, 7.4, 8.7, 9.3 e 10.4, registro dos cinco cenários, adicional e declaração de IA. Acrescentados trechos reais por cenário. A compreensão deve ser defendida pelo aluno. |

Foram corrigidos dois testes que fixavam as portas nativas em 4078 mesmo
quando executados no Compose (portas internas 4000–4002). Agora verificam
isoladamente as configurações Windows e Docker: **120 testes Python passaram
em cada ambiente**. Essa falha era da verificação; a configuração da aplicação
já distinguia portas internas e públicas.

O novo `scripts/verificar_casos_avaliacao_sprint4.py` executa os casos antes
sem evidência específica: destino inexistente sem débito, líder participante
e comprovantes de ABORT e COMMIT no S3, DynamoDB e API. Os demais ensaios
usam `scripts/verificar_docker_sprint4.py`, `verificar_nuvem_sprint4.py` e
`verificar_mensageria_docker_sprint4.py`; execute-os sequencialmente para
não sobrepor recriações de containers. Cada execução usa contas próprias.

Os **13 PNGs enumerados** pelo roteiro estão presentes (o texto diz 12,
mas lista 13), além do [vídeo existente](../videos/ICEIBank-sprint-4-0.5x.mp4)
e do [diagrama atualizado](diagramas/implantacao-sprint4.png).
Os dados de 04/12 foram preservados; a nova execução está separada em
`evidencias/sprint4/auditoria-20261206/`.

Limites do aceite: Flutter foi testado como aplicativo Web e por testes Dart,
sem alegação de ensaio Android nativo nesta revisão. O bloqueio do 2PC, a
recuperação pela coordenadora original, a falta de leitura distribuída atômica
e o vetor reiniciado são limites expressos do exercício, explicados nas
respostas. Nenhuma implantação AWS real foi realizada. O `.env` permanece
ignorado; somente `.env.example` é versionado.
