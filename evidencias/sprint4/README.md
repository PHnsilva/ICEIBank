# Evidências do Sprint 4

A execução registrada usa **três processos Python reais**, RabbitMQ local e
arquivos duráveis entre reinícios. O script de teste reinicia os processos
explicitamente. Os resultados estão em [nativo/cenarios.json](nativo/cenarios.json).
Os logs vetoriais da execução também estão em nativo/eventos-agencia-*.jsonl.
A gravação mostra as consultas e os estados obtidos nesta execução, com código
ao lado e legendas. As telas são identificadas como validação nativa.

[Vídeo de demonstração em 0,5×](../../videos/ICEIBank-sprint-4-nativo-0.5x.mp4)

## Situação dos prints solicitados

O enunciado anuncia 12 capturas e enumera 13. A tabela abaixo acompanha as 13.

| Evidência | Resultado disponível |
| --- | --- |
| compose-up.png | Pendente de Docker disponível. |
| persistencia-volume.png | Pendente de volumes Docker. O [reinício de processo](nativo/persistencia-processo.png) preservou saldo e conta. |
| token-interno-401.png | [Rota sem token recebe 401](nativo/token-interno-401.png), ensaio nativo. |
| 2pc-commit.png | [Decisão COMMIT e confirmações](nativo/2pc-commit.png), ensaio nativo. |
| 2pc-abort.png | [ABORT por saldo insuficiente](nativo/2pc-abort.png), ensaio nativo. |
| falha-participante.png | [Participante cai após gravar SIM](nativo/falha-participante.png), ensaio nativo. |
| falha-coordenador.png | [Aborto presumido após reinício](nativo/falha-coordenador.png), ensaio nativo. |
| bloqueio.png | [Reserva de R$ 50,00 e saque recusado](nativo/bloqueio.png), ensaio nativo. |
| transacoes-js.png | [Estado consultado pelo script](nativo/transacoes-js.png), ensaio nativo. |
| localstack-saude.png | Pendente de Docker e token LocalStack Hobby. |
| comprovante-s3-dynamo.png | Pendente de execução integrada no LocalStack. Os contratos boto3 foram testados com Stubber. |
| api-comprovante.png | Pendente de execução integrada da segunda Lambda pelo API Gateway. |
| nuvem-fora-do-ar.png | [Transferência com endpoint local de nuvem inacessível](nativo/nuvem-fora-do-ar.png). O ensaio com LocalStack efetivamente parado permanece pendente. |

Também foram capturados o [participante fora do ar](nativo/participante-fora-do-ar.png)
e o [COMMIT concluído após queda](nativo/commit-apos-queda.png).
A pasta regressao contém novas capturas da continuidade do frontend e do JWT.

## Validação realizada

A suíte Python e os testes ponta a ponta passaram: **128 testes**. A análise
Flutter não apontou problemas e seus **5 testes** passaram em uma cópia de
trabalho fora da sincronização do OneDrive. Após os ajustes finais de persistência e vínculo à coordenadora original,
os 45 testes de contas, histórico, transferências e outbox foram repetidos e passaram.
Esse conjunto inclui um teste adicional de decisão após troca de liderança.
Os ensaios nativos foram repetidos após esses ajustes. Os registros estão em
[revalidacao/cenarios.json](revalidacao/cenarios.json) e nos logs da mesma pasta.
Os testes serverless usam contratos boto3; não substituem a execução no LocalStack.

## Limites e retomada

A placa ASUS PRIME H510M-A está com a virtualização de hardware desativada.
Os recursos Windows WSL e Plataforma de Máquina Virtual foram habilitados
com aprovação de administrador e aguardam reinicialização. A ativação no firmware
exige entrar na BIOS. Depois disso, verificar VT,
instalar/configurar Docker Desktop com backend Linux e configurar o token
LocalStack Hobby no .env local.

Os arquivos Docker Compose, inicialização e handlers serverless foram
preparados e receberam verificações estáticas e testes de contrato. As etapas
integradas pendentes acima permanecem abertas. O vídeo atual mostra somente
os componentes que foram executados.

Os cinco cenários preservaram a soma de R$ 400,00 e liberaram as reservas ao
final da estabilização. Durante o bloqueio, a reserva ficou presa até a
coordenadora original voltar, conforme esperado para 2PC.
