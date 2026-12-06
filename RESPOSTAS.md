# Respostas

As seções iniciais abaixo registram a entrega histórica da Sprint 1. A evolução
vigente está na seção **Sprint 2**, ao final; crédito REST e Lamport deixaram de
ser usados pela aplicação atual.

## Seção 6.4 — Relógio lógico de Lamport

1. Ao receber uma mensagem, a agência usa `max(local, recebido) + 1` para garantir
   que o evento de recebimento fique logicamente depois tanto dos eventos que ela já
   observou quanto do evento de envio representado pelo timestamp recebido.
2. Se a Agência 0 está no timestamp 10 e recebe uma mensagem com timestamp 3, seu
   novo timestamp é `max(10, 3) + 1 = 11`.
3. Um valor alto indica que a agência já avançou por muitos eventos locais e/ou
   incorporou timestamps recebidos. Ele não prova que a agência executa mais rápido.
   Da mesma forma, um valor baixo não prova lentidão: a agência pode apenas ter
   processado menos eventos ou recebido menos mensagens. O relógio é lógico, não uma
   medida de duração nem de desempenho.

## Seção 8.3 — Transferências distribuídas

1. Uma transferência local ocorre inteiramente dentro de um processo e não envia
   mensagem para outra agência. Por isso, seus débito e crédito são eventos locais e
   não exigem `ao_enviar()` nem `ao_receber()`.
2. Na falha remota conhecida desta etapa, a conta de origem já foi debitada antes da
   tentativa HTTP. Se o destino estiver indisponível ou rejeitar o crédito, esse débito
   permanece aplicado e um evento `TRANSFERENCIA_FALHOU` é registrado.
3. O dinheiro sai da origem sem a garantia de entrar no destino. Portanto, o sistema
   pode ficar inconsistente e deixar de preservar o saldo total entre as agências.
4. Uma evolução possível é o protocolo de commit em duas fases (2PC), coordenando a
   preparação e a confirmação das duas agências. Outra é uma Saga, na qual uma ação
   compensatória devolveria o valor à origem quando o crédito remoto falhasse.

Essa inconsistência é intencional na Sprint 1 e está prevista para tratamento apenas
na Sprint 4; não há rollback, repetição automática, idempotência, 2PC ou Saga nesta etapa.

## Seção 10 — Linha do tempo unificada

### Observação real dos logs

Na execução de 31 de agosto de 2026, foram observados três eventos independentes de
criação de conta com o mesmo timestamp Lamport 1:

| Agência | Evento | Timestamp Lamport | Hora de parede (UTC) |
| --- | --- | ---: | --- |
| `agencia-0` | `CRIAR_CONTA` da conta 0 | 1 | `2026-08-31T23:43:20.684728Z` |
| `agencia-1` | `CRIAR_CONTA` da conta 1 | 1 | `2026-08-31T23:43:24.852321Z` |
| `agencia-2` | `CRIAR_CONTA` da conta 2 | 1 | `2026-08-31T23:43:26.918822Z` |

Essas criações foram feitas por requisições independentes e não houve mensagem entre
as agências ligando os eventos; por isso, neste cenário observado, eles são concorrentes.
Na captura final, a marca aparece como `[EMPATE x4]` porque a Agência 1 foi reiniciada
durante o ensaio de indisponibilidade. O novo processo começou novamente em 0 e gravou
outra `CRIAR_CONTA` com Lamport 1 às `2026-08-31T23:49:55.189275Z`. Esse evento posterior
não faz parte do trio inicial usado na comparação acima.

O script marcou o empate e usou `horaParede` somente como critério secundário de
apresentação. A ordem de parede Agência 0, Agência 1 e Agência 2 coincidiu com a ordem
exibida. Essa coincidência não demonstra causalidade e dependeria de relógios físicos
adequadamente sincronizados.

### Seção 10.3 — Conclusões conceituais

1. Timestamps Lamport diferentes, sozinhos, não provam que existe relação causal.
2. O relógio de Lamport garante que, se um evento `a` causou um evento `b`, então
   `L(a) < L(b)`. A recíproca não é garantida: `L(a) < L(b)` não prova que `a` causou `b`.
3. Relógios de Lamport sozinhos não conseguem distinguir concorrência com certeza.
4. Relógios vetoriais são motivados porque carregam informação por participante e
   conseguem distinguir ordem causal de eventos concorrentes.

## Seção 11 — Autenticação JWT

1. O login `POST /auth/login` verifica usuário e senha (hash Argon2id) e emite um
   JWT assinado com HS256. O cliente envia `Authorization: Bearer <token>` nas
   operações seguintes. O servidor valida assinatura, algoritmo fixo, emissor,
   destinatário, sujeito, tipo, início de validade e expiração em cada requisição.
2. JWT tem cabeçalho, payload e assinatura. O payload é codificado, não criptografado:
   nunca contém senha ou segredo. A assinatura detecta alterações, mas não oculta
   os dados. `sub` identifica o operador; `iat`, `nbf` e `exp` usam tempo físico UTC,
   não o relógio de Lamport, que não mede duração.
3. O token do operador dura 900 segundos por padrão (`JWT_TTL_SECONDS`). Sem token,
   com assinatura inválida ou após expirar, a API responde 401 com
   `WWW-Authenticate: Bearer`; nenhum saldo ou relógio é alterado. Um novo login
   é necessário após expirar. Não existe refresh token nesta Sprint.
4. Autenticação verifica identidade; autorização define operações permitidas.
   Nesta demonstração há um operador acadêmico que pode administrar todas as
   contas; não se implementa propriedade de conta por usuário. Todas as rotas de
   contas e transferências exigem JWT. Login, frontend, configuração pública das
   agências e documentação OpenAPI são públicos e não expõem dados bancários.
5. As agências usam uma chave diferente da chave de usuários e tokens de serviço
   de 30 segundos, com sujeito da origem, audiência exclusiva do destino e SHA-256
   do caminho e corpo da mensagem dentro da assinatura. O destino confere origem,
   destino e integridade antes de avançar Lamport ou creditar. Um token de usuário
   não autoriza crédito remoto; o JWT do usuário não é repassado ao destino.
6. Segredos aleatórios ficam no `.env` ignorado pelo Git, iguais nas três instâncias,
   e a aplicação recusa configuração ausente/fraca ou chaves iguais. A senha só
   fica como hash Argon2id. `scripts/configurar_demo.py` gera chaves sem sobrescrever
   um `.env` existente. A senha de demonstração é pública e exclusiva para uso local.
7. As três agências escutam somente em loopback. A assinatura autentica as mensagens,
   mas HTTP não fornece confidencialidade: em máquinas distintas seria obrigatório
   usar HTTPS/TLS e gerir/rotacionar segredos. Chaves compartilhadas pressupõem
   confiança entre as três agências. Tokens Bearer roubados podem ser reutilizados
   até expirar; não há revogação, proteção contra replay nem idempotência nesta
   etapa, coerentemente com o escopo de consistência das Sprints seguintes.

Referências de implementação: [FastAPI — JWT e hashing](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)
e [PyJWT — validação de claims](https://pyjwt.readthedocs.io/en/stable/api.html).

## Seção 12 — Frontend web e decisões de projeto

1. O frontend usa HTML, CSS e JavaScript sem framework e é servido pelo próprio
   FastAPI em `/`. Assim, as três agências oferecem a mesma interface e não é
   necessário um quarto servidor ou processo de build. O navegador descobre o
   mapeamento fixo em `/config`; a seleção altera a URL da API chamada.
2. O fluxo é login → seleção da agência → consulta da conta → operação. Há depósito,
   saque, transferência local, transferência entre agências e abertura de conta
   de demonstração. O particionamento continua `id % 3`; o frontend mostra a agência
   do destino e verifica o tipo de transferência, mas a API permanece responsável
   por validar conta, valor e saldo. Valores são enviados como strings decimais;
   a formatação de moeda no navegador não participa dos cálculos do servidor.
3. O JWT fica somente em memória JavaScript. Recarregar a página ou sair descarta
   a sessão; não se grava token ou senha em localStorage, URLs ou logs. A senha é
   limpa após login. A expiração também é observada na interface e qualquer 401
   da API encerra a sessão e apresenta uma mensagem para entrar novamente.
4. Erros HTTP são exibidos com status, `detail` e campos de validação. Falhas de
   rede têm mensagem própria e não são repetidas automaticamente. Após erro de
   movimentação, a interface tenta atualizar o saldo, inclusive no 502 conhecido
   em que o débito permanece aplicado. Se não conseguir consultar, limpa o saldo
   para não apresentar um valor antigo como atual.
5. Controles ficam desabilitados durante cada requisição para evitar envio duplo e
   troca de agência em andamento. Trocar a agência ou editar o número limpa a conta
   selecionada. As mensagens e os nomes usam `textContent`, evitando interpretar
   HTML recebido da API. Há labels, foco visível, mensagens acessíveis, layout móvel
   e estados de sucesso/erro. CORS permite apenas as origens locais das três agências.
6. MVC permanece: estado/modelos em `estado_agencia.py`, regras HTTP nos controllers,
   serviços de autenticação/relógio/registro e apresentação em `agencia/frontend`.
   Evitou-se adicionar React/Node/build porque formulários simples e Fetch atendem
   ao escopo sem duplicar a lógica bancária existente.

## Funcionalidade adicional obrigatória — Histórico por conta

**Escolha e valor:** o operador pode conferir como o saldo mudou, identificar crédito
local/remoto e perceber uma transferência que falhou depois do débito. O saldo
isolado não explica esses acontecimentos; um histórico por conta torna-os verificáveis.

**Endpoint:** `GET /contas/{id}/historico?offset=0&limite=50`, protegido pelo JWT do
operador. Retorna `idConta`, `saldoAtual`, `eventos`, `total`, `offset` e `limite`.
Cada evento contém agência, tipo, `timestampLamport`, `horaParede` UTC e detalhes
(valor, saldo após o evento e identificadores, conforme o tipo). A ordem é a ordem
de registro local, com timestamps Lamport crescentes. O limite permitido é 1–100;
offset negativo ou limite inválido retorna 422; conta ausente retorna 404.

**Implementação:** `RegistroEventos` indexa os eventos já registrados, sem gerar
outro evento Lamport nem duplicar a lógica de movimentação. Débito pertence somente
à origem; crédito pertence somente ao destino. A consulta usa o lock do estado e
obtém um snapshot copiado do registrador. Assim, o saldo e a lista são consistentes
no instante da consulta. Falhas remotas aparecem como débito seguido de falha,
preservando a limitação intencional da Sprint 1.

**Persistência:** o histórico consultável é do processo atual, assim como as contas
em memória. Os arquivos JSONL históricos permanecem no disco, mas não são carregados
como extrato de uma conta recriada após reiniciar: isso misturaria saldos de execuções
diferentes. O consumo de memória cresce com os eventos; persistência e retenção
ficam para uma evolução do projeto, sem introduzir banco de dados nesta Sprint.

**Interface e comprovação:** a seção Histórico permite consultar e carregar mais
eventos, mostra data/hora local, tipo, valor e saldo do evento. Ao trocar conta ou
agência, ou movimentar o saldo, a lista é limpa e pode ser consultada novamente.
Testes em `agencia/tests/test_historico.py` cobrem isolamento, paginação, autorização,
rejeições, crédito remoto, falha remota e reinício. O teste de navegador
`test_historico_conta_com_endpoint_real` usa as três agências reais e produz
`evidencias/sprint1/funcionalidade-adicional.png`.

## Revisão final e compatibilidade com as seções 1–10

A revisão identificou que uma transferência para destino **local** inexistente já
restaurava o saldo, mas deixava somente o evento de débito no log. Foi acrescentado
`ESTORNO_LOCAL` com saldo restaurado para que o novo histórico seja fiel ao estado.
O status 404 e o saldo final permanecem iguais; a falha **remota** continua sem
restauração, como exigido na Sprint 1. Não foi introduzida compensação distribuída.

Também foi impedido que uma resposta atrasada repopule a conta após a sessão
expirar, e mensagens de agência com corpo não-objeto passam a ser rejeitadas com
401 antes do relógio. Os testes incluem falha remota real na interface (502 e
saldo debitado) e expiração durante uma consulta. Para o timer de frontend, o teste
avança somente o relógio do navegador; a evidência JWT expirado usa espera real.

O checklist operacional está em `CHECKLIST_SPRINT1.md` e o método das capturas em
`evidencias/sprint1/README.md`. O enunciado original da disciplina não está presente
no repositório; as respostas acima cobrem os requisitos fornecidos na solicitação
de continuação. O vídeo de apresentação foi expressamente excluído desta entrega.

Verificação final de 07/09/2026: **99 testes passaram**, sendo 90 de backend e 9 de
navegador. O ciclo real pelas três agências foi confirmado pelas APIs, com saldo
total final de R$ 415,00. Saída, datas e saldos estão em
`evidencias/sprint1/verificacao.txt` e `evidencias/sprint1/fluxo-tres-agencias.json`.
Permanece um aviso de depreciação do TestClient/Starlette já presente na base;
nenhum teste falhou. As sete novas capturas foram conferidas visualmente.

---

## Sprint 2 — Parte B, seção 6.4: relógio vetorial

1. Com dez agências, cada vetor passa de três para dez contadores. O tamanho da
   mensagem e o trabalho de mesclar/comparar vetores crescem linearmente com o
   número de participantes. Dez posições são pequenas neste exercício, mas um
   sistema com muitos participantes precisaria considerar custo de rede,
   armazenamento e associação estável entre posições e processos.
2. `[3,1,0]` aconteceu antes de `[3,2,0]`: a primeira lista é menor ou igual
   posição a posição, e há desigualdade estrita na posição 1. A comparação do
   código retorna `ANTES`.
3. `[3,1,0]` e `[1,3,0]` são concorrentes: o primeiro é maior na posição 0,
   enquanto o segundo é maior na posição 1. Nenhum domina o outro; a comparação
   retorna `CONCORRENTES`.

## Sprint 2 — Parte C, seção 7.5: mensageria e resiliência

1. No ensaio real de 04/10/2026, a conta 1 foi criada com 100,00 e a Agência 1
   encerrada. A Agência 0 publicou 15,00 e respondeu HTTP 200 com
   `status=publicada`, ficando com 85,00. O RabbitMQ manteve a mensagem na fila
   sem consumidores. Quando a Agência 1 voltou, `GET /contas/1` retornou 404:
   o novo processo não carregou as contas do anterior. O consumidor recebeu o
   vetor `[3,0,0]`, registrou `CREDITO_REMOTO_FALHOU` com motivo
   `conta não encontrada` e, após uma nova entrega imediata malsucedida, rejeitou
   definitivamente a mensagem. A DLQ preservou o crédito com
   `x-death.reason=rejected`. A mensagem foi entregue; a falha foi a perda do
   estado em memória, não o desaparecimento da publicação. Os resultados reais
   estão em `evidencias/sprint2/resiliencia.json`, nos logs e no print correspondente.
2. Na Sprint 1, o destino desligado fazia a chamada HTTP falhar, retornando 502
   após o débito. Agora o destino pode estar desligado e a publicação ainda
   funcionar: a fila durável retém a mensagem persistente até reconectar.
   Entretanto, publicação não confirma crédito, e durabilidade do broker não
   persiste as contas. Ainda pode haver dinheiro debitado sem crédito, e falhas
   de publicação/acknowledgement podem deixar resultados incertos ou provocar
   redelivery. Não há compensação distribuída, persistência de contas ou
   garantia de processamento exatamente uma vez nesta etapa.
3. O consumidor não recebe JWT HTTP; a autenticação ocorre na conexão AMQP, e
   as permissões do broker delimitam quem pode configurar, publicar e consumir.
   Isso constitui uma fronteira de confiança, não uma ausência total de
   autenticação. Quem obtiver credenciais com permissão de publicação poderá
   produzir créditos: o consumidor valida valores, vetor, origem e partição,
   mas não prova criptograficamente a identidade de cada produtor. No ensaio,
   o RabbitMQ usa `guest` somente em loopback e um vhost aleatório exclusivo.
   Para CloudAMQP, a URL AMQPS fica no ambiente/.env, sem ser versionada;
   credenciais e permissões devem ser restritas aos participantes autorizados.
   Tokens JWT de usuário continuam obrigatórios nas operações REST bancárias.

## Sprint 2 — Parte D, seção 8.3: linha do tempo causal

1. O vetor registra conhecimento por participante. Local e envio incrementam
   a posição da agência; recebimento faz máximo componente a componente e
   incrementa a posição local. Assim, `V1 < V2` em ordem parcial representa
   precedência causal, enquanto dois vetores incomparáveis representam
   concorrência. O escalar Lamport não carrega essas diferenças por participante;
   sua ordem estrita não prova causalidade na direção inversa.
2. No ensaio próprio, `CRIAR_CONTA` da Agência 0 com `[1,0,0]` e
   `CRIAR_CONTA` da Agência 1 com `[0,1,0]` apareceram como concorrentes.
   Foram requisições independentes, sem transferência ligando as criações.
   A hora de parede exibida em sequência não cria causalidade. Já o débito
   `[2,0,0]` aconteceu antes do crédito remoto `[3,2,0]`, e esse par não foi
   listado como concorrente. `evidencias/sprint2/causal.json` registra as
   verificações; `linha-do-tempo-causal.png` mostra a saída do script Python.
3. Comparar todos os pares custa O(n² × a), em que `a` é o número de agências
   (três fixas aqui). Milhões de eventos gerariam um volume impraticável de
   comparações e de saída. É possível restringir a investigação a uma execução,
   intervalo, transação ou conjunto de participantes; manter índices vetoriais
   e fronteiras de eventos; e consultar um grafo causal conforme a necessidade.
   Dividir a análise em janelas exige preservar as dependências entre elas.
   Se a pergunta exigir enumerar todos os pares concorrentes, a própria resposta
   pode ter tamanho quadrático: um índice não elimina esse custo de saída.

## Sprint 2 — Funcionalidade adicional: fila de mensagens não processadas

O RabbitMQ declara uma exchange topic durável `iceibank.nao-processadas` e uma
DLQ durável por agência, `fila-agencia-<id>.nao-processadas`. Cada fila principal
tem `x-dead-letter-exchange=iceibank.nao-processadas`; a routing key original
`agencia.<id>.creditar` direciona a mensagem para a DLQ correspondente.

Crédito bem processado recebe ack manual. Se a mensagem é válida, mas a conta
não existe, o recebimento e a falha são registrados e o consumidor rejeita com
requeue na primeira entrega. Se a nova entrega também falhar (`redelivered`),
rejeita sem requeue: o broker move a mensagem para a DLQ. Mensagens inválidas
também têm esse limite; erros internos inesperados seguem diretamente à DLQ.
Não há ciclo infinito nem consumidor automático da DLQ. Uma mensagem já marcada
como redelivery após interrupção também não recebe uma terceira tentativa.

O ensaio adicional confirmou mensagem persistente (`delivery_mode=2`) e
`x-death.reason=rejected`. Depois de recriar a conta 1 com 1,00, o saldo ficou
em 1,00: a mensagem retida na DLQ não foi reaplicada silenciosamente. A DLQ
preserva material para diagnóstico, mas não devolve dinheiro à origem nem
garante consistência. Reprocessamento com idempotência e ações compensatórias
permanece fora do escopo desta sprint.

Implementação em `agencia/app/services/mensageria.py`; teste real em
`tests/e2e/test_sprint2.py`; demonstração em `scripts/demonstrar_sprint2.ps1 adicional`;
evidências em `evidencias/sprint2/adicional.json` e `funcionalidade-adicional.png`.
A implementação adicional tem commit próprio.

## Sprint 2 — Continuidade e transparência

Python/FastAPI, MVC, particionamento, Decimal, JWT, frontend e histórico foram
mantidos. O frontend informa **publicação assíncrona** e orienta consultar o
destino; não apresenta saldo de destino como se o crédito já estivesse aplicado.
Os testes usam três servidores reais e RabbitMQ real. Dublês são usados somente
nos testes isolados de backend; o cenário de integração e os prints não dependem deles.

Foi utilizado **Codex (OpenAI)** para apoiar implementação, testes, documentação
e captura das evidências. Os resultados documentados vêm das execuções reais
registradas. O autor deve revisar o código e compreender as decisões antes da
apresentação e entrega; esta declaração não afirma que essa revisão humana já ocorreu.

Referências consultadas: [aio-pika — integração assíncrona](https://docs.aio-pika.com/quick-start.html),
[RabbitMQ — confirmações](https://www.rabbitmq.com/docs/confirms) e
[RabbitMQ — dead-letter exchanges](https://www.rabbitmq.com/docs/dlx).

## Sprint 3

### 5.5 · Eleição por Bully

1. Cada agência candidata consulta apenas as de ID maior. A maior entre as que
   respondem consegue prosseguir sem receber um OK de uma agência acima dela.
   A menor ID também poderia ser a prioridade, desde que todos invertessem a
   regra de consulta e de aceitação dos anúncios. A implementação segue a ordem
   do Bully apresentada no roteiro.
2. Declarações transitórias são esperadas se uma agência começar antes das
   superiores ou se os pedidos vencerem o timeout. Um `TORNOU_LIDER` registra
   uma decisão local. A convergência é observada quando as agências acessíveis
   passam a informar a mesma líder em `/bully/lider`.
3. Sem autenticação, uma chamada externa poderia provocar novas eleições e
   tráfego, ou interferir na liderança informada. O código reaproveita o JWT
   interno e o vincula à agência de origem, ao destinatário, à rota e ao corpo.
   A consulta pública informa somente o ID local e o da líder conhecida.

### 6.4 · Heartbeat e failover

1. Com 100 ms, uma seguidora faz cerca de dez consultas por segundo quando as
   respostas são rápidas. Isso detecta uma queda cedo, mas aumenta o tráfego
   e o trabalho da líder. Com 60 s, uma queda logo após um batimento pode
   ficar invisível por quase um minuto, além dos prazos de rede e eleição.
2. A Agência 2 pode reassumir ao voltar, pois a prioridade é fixa. Isso é
   coerente com a regra do roteiro. Em um sistema no qual a líder coordenasse
   transações, uma troca espontânea no meio de uma operação poderia deixar
   trabalho em andamento sem o coordenador original. A recuperação teria de
   distinguir ações da líder antiga e decidir se retoma ou desfaz a operação.
3. Uma resposta que leve mais de 1 s é tratada como indisponibilidade na
   configuração padrão. Isso pode iniciar uma eleição desnecessária ou fazer
   uma agência menor se declarar líder temporariamente. O maior ID acessível
   volta a prevalecer tão logo as respostas cheguem dentro dos prazos.

### 7.3 · Histórico de liderança

1. No ensaio com três processos iniciados em paralelo, houve **zero trocas**
   até a estabilização. Somente a Agência 2 registrou `TORNOU_LIDER` na
   partida, embora as três tenham iniciado candidaturas. Depois da queda e
   do retorno, o histórico registrou **2 → 1 → 2**. As candidaturas adicionais
   enviam pedidos a IDs superiores. Anúncios, registros e espera de timeout
   consomem rede, processamento e tempo mesmo quando a decisão final coincide.
   Veja `evidencias/sprint3/historico-lideranca.png`.

### 8.3 · App Flutter

1. O painel consulta as três agências a cada dois segundos, em paralelo, em
   primeiro plano. O intervalo mantém a troca visível em poucos segundos e
   limita as chamadas no celular. O app pausa as consultas em segundo plano
   e volta a consultar quando retoma a tela.
2. Se as agências que respondem indicarem líderes diferentes, o painel mostra
   a liderança como indisponível durante a transição. A líder também precisa
   estar entre as agências que responderam. A próxima consulta exibe a líder
   assim que as respostas concordarem.
3. O app reutiliza as rotas, o login JWT, o roteamento da conta pelo módulo
   três e o significado de uma transferência publicada no RabbitMQ. Em Flutter,
   o formulário acompanha o ciclo de vida da tela. As falhas de rede podem
   ocorrer durante uma ação, então a interface mantém uma cópia do saldo e
   uma fila com indicação visual das operações ainda pendentes.

### 9.6 · Sincronização

1. O mesmo saldo pode reaparecer depois de um depósito seguido de um saque.
   O vetor avança mesmo quando o saldo líquido coincide e permite distinguir
   estados iguais, anteriores, posteriores ou concorrentes em relação ao
   estado conhecido pelo app. A versão da instância também distingue vetores
   repetidos se o processo for reiniciado.
2. O relógio é da agência. Uma ação de outra conta, um crédito via RabbitMQ
   ou uma mensagem de eleição pode avançar o mesmo relógio sem mudar o saldo
   consultado. A regra é conservadora e reutiliza o relógio do Sprint 2.
   Uma versão por conta exigiria atualizá-la em todos os caminhos de escrita,
   incluindo transferências locais e créditos remotos, e comparar saldo e
   versão juntos durante a sincronização.
3. No 409, o app salva o saldo da resposta, retira a projeção otimista e
   mantém um aviso para cada operação afetada da conta. A pessoa pode dispensar
   o aviso e enviar um novo pedido depois de revisar o estado real. Repetir
   automaticamente sobre o novo saldo poderia executar uma decisão que já
   deixou de fazer sentido.

### 10.3 · Offline-first

1. Foi escolhido o [Hive CE](https://pub.dev/packages/hive_ce) para armazenar por
   conta e por sessão lógica do operador um conjunto pequeno de dados em
   chave-valor. Saldo, vetor e fila são gravados juntos em uma entrada. A
   alternativa SQLite via sqflite ofereceria consultas e transações entre
   registros. Drift acrescentaria uma camada de consultas tipadas, útil para
   um armazenamento mais relacional.
2. O app exibiu a operação recusada com a mensagem **Conflito de sincronização.
   Revise a operação.**, substituiu o saldo anterior pelo valor enviado em
   `contaAtual` e removeu o saldo provisório de **R$ 110,00**. O depósito feito
   em outro cliente elevou o saldo real a **R$ 125,00**. O saque rejeitado ficou
   à vista como registro da tentativa, fora da fila de sincronização.
3. Mostrar um saque ou depósito provisório como definitivo faria a pessoa
   tomar decisões com base em um valor ainda sujeito a rejeição. O app exibe
   **Saldo confirmado** e **Saldo provisório** separadamente e identifica cada
   pendência. O servidor decide pela aplicação após comparar o vetor e validar
   o valor e o saldo. O mesmo identificador permite repetir uma sincronização
   cuja resposta se perdeu sem reaplicar a movimentação.

### Funcionalidade adicional e uso de IA

O intervalo do heartbeat e o timeout HTTP podem ser configurados por instância
com `BULLY_HEARTBEAT_SEGUNDOS` e `BULLY_TIMEOUT_SEGUNDOS`. Os padrões são 3 s
e 1 s, e os valores efetivos são registrados na inicialização. A demonstração
usa 1,5 s e 0,5 s, com captura em
`evidencias/sprint3/funcionalidade-adicional.png` e commit próprio.

Foi utilizado **Codex (OpenAI)** na implementação, nos testes, na documentação
e na preparação das capturas. Antes da entrega, o autor deve revisar as
decisões e estar preparado para explicar a eleição e a fila offline.

## Sprint 4

### 5.10 · Persistência e containers

1. O temporário impede que o arquivo definitivo fique com metade de um JSON.
   O código escreve, faz flush e fsync e usa os.replace. No Linux também
   sincroniza o diretório. Se a escrita falhar, o estado em memória volta ao
   snapshot confirmado. Um teste injeta OSError e verifica o saldo preservado.
2. Sem volume, recriar um container perderia contas, reservas e promessas.
   Um participante que esquecesse SIM poderia liberar dinheiro já prometido
   ou rejeitar uma decisão válida. O Compose monta um volume por agência.
   docker compose restart agencia-0 preservou conta e saldo no volume.
   Os cenários 2 a 4 confirmaram reinício automático, com RestartCount=1.
3. O vetor reinicia como previsto pelo roteiro. Se o log antigo chegou a
   [20,4,7], o primeiro evento da nova instância pode ser [1,0,0], embora
   seja posterior em tempo real. É possível persistir o vetor junto do estado
   e restaurá-lo antes de emitir eventos, ou acrescentar uma época ao relógio.
   O campo versaoAgencia muda no reinício e protege a base offline. Ele não
   converte o log inteiro em uma sequência causal contínua entre processos.
4. O token impede chamadas internas sem o segredo, mas seu portador pode
   enviar decisões a qualquer agência. A comparação usa tempo constante.
   Uma rede privada, TLS mútuo e identidades com permissões por serviço
   ofereceriam proteção mais forte. O ambiente didático publica portas
   somente no loopback.

### 6.6 · Participante

1. SIM é uma promessa. Persistir antes da resposta garante que uma queda não
   faça a agência esquecer o dinheiro reservado. Se a resposta precedesse
   a escrita, a coordenadora poderia decidir COMMIT após uma promessa perdida.
2. A repetição devolve o voto ou confirma o resultado existente. A chave
   inclui txId e tipo da operação. Conta, reserva e estado final são gravados
   juntos. Os testes repetem preparação, decisão e pedido público, inclusive
   depois de reiniciar a instância, e verificam aplicação única.
3. Depois de SIM, timeout só informa que a resposta não chegou. A decisão
   pode ser COMMIT e estar em entrega a outra participante. O participante
   consulta sua coordenadora original e mantém a reserva enquanto tem dúvida.
4. A reserva reduz disponível sem alterar saldo na votação. Sem ela, duas
   transferências poderiam votar SIM usando o mesmo dinheiro. Os testes
   reservam R$ 80,00, recusam outro débito equivalente e um saque de R$ 30,00.
   O ensaio concorrente envia dois débitos de R$ 60,00 e somente um conclui.

### 7.4 · Coordenadora

1. Uma decisão gravada pode ser reenviada após a queda. Comunicar antes de
   gravar permitiria que uma agência aplicasse COMMIT e a coordenadora
   voltasse sem saber o que havia decidido.
2. PREPARANDO sem decisão não pode ter produzido um COMMIT válido. Na
   recuperação, o aborto presumido preserva essa regra. Presumir COMMIT
   poderia confirmar um pedido para o qual uma participante recusou o voto.
3. Coordenadora e participante podem ser o mesmo processo. A implementação
   libera o lock de estado antes das chamadas HTTP e faz as operações locais
   pelas mesmas rotas internas. O teste local usa débito e crédito na Agência 0
   e verifica que ambas as participações são aplicadas juntas no snapshot.
4. O débito seguido de publicação do Sprint 2 deixava uma janela de perda do
   crédito. No Sprint 4, uma decisão única é gravada e entregue repetidamente.
   O custo inclui mais mensagens, fsync, reservas e espera pela coordenadora.
   Durante o bloqueio, a disponibilidade é reduzida.

### Parte D · Registro dos cenários observados

Os ensaios abaixo foram executados com três agências Python em containers,
RabbitMQ em Docker, volumes e restart: on-failure. O script
verificar_docker_sprint4.py registrou os reinícios automáticos. Os dados
estão em evidencias/sprint4/docker/cenarios.json, com logs vetoriais da mesma
execução. As capturas da raiz incluem Get-Date em um console PowerShell real.

A soma inicial foi R$ 400,00 em quatro contas. Antes dos cenários foi realizada
uma transferência de R$ 10,00, deixando origem com R$ 90,00 e destino com
R$ 110,00. A soma e as reservas são verificadas depois da estabilização.

| Cenário | Ação e expectativa | Resultado observado |
| --- | --- | --- |
| 1 | Parar a Agência 1 antes da fase 1. Esperar ABORT por timeout. | HTTP 422 com ABORT. Depois do retorno, as confirmações completaram. Saldos R$ 90,00 e R$ 110,00, sem reserva presa. |
| 2 | Participante 0 cai após gravar SIM e antes da resposta. Esperar ABORT e resolução após retorno. | A promessa persistiu. O coordenador abortou, o processo voltou e liberou a reserva. Saldos preservados. |
| 3 | Coordenadora 2 cai antes de decidir. Esperar aborto presumido. | A API retornou 503. A recuperação registrou 2PC_ABORTO_PRESUMIDO, entregou ABORT e liberou as reservas. |
| 4 | Coordenadora 2 cai após gravar COMMIT. Esperar conclusão após retorno. | A API retornou 503. O COMMIT durável foi entregue depois do reinício. Origem R$ 80,00, destino R$ 120,00. |
| 5 | Manter a coordenadora parada antes da decisão. Esperar bloqueio e saque recusado. | Reserva de R$ 50,00, saldo R$ 80,00 e disponível R$ 30,00. Saque de todo o saldo retornou 422. Após retorno, ABORT liberou os R$ 50,00. |

Os logs incluem 2PC_VOTO_SIM, 2PC_DECISAO_ABORT, 2PC_RESOLVIDA_POR_CONSULTA,
2PC_ABORTO_PRESUMIDO, 2PC_CONCLUIDA e
2PC_BLOQUEADA_AGUARDANDO_COORDENADOR, conforme o cenário.
Na revisão de 06/12/2026, os cinco cenários foram repetidos com SNS ativo.
Os [trechos reais por cenário](evidencias/sprint4/auditoria-20261206/falhas.md)
incluem txId, agência, horário e vetor; os resultados e comprovantes estão
na mesma pasta. Todos preservaram a soma de R$ 400,00 após estabilização,
com reservas liberadas após o retorno da coordenadora original.
Um ensaio adicional derrubou o participante antes de aplicar uma decisão
COMMIT e verificou sua recuperação por reentrega.

A soma de R$ 400,00 e a ausência de reservas foram verificadas ao final de cada
cenário. O estado em entrega não oferece uma consulta atômica das duas agências.
Ler origem e destino em momentos diferentes pode mostrar um débito antes do
crédito durante a conclusão. Essa limitação foi registrada explicitamente.

### 8.7 · Falhas

1. SIM promete obedecer à decisão e não exige COMMIT. A coordenadora pode
   abortar por um voto perdido. A participante descobre ABORT por consulta
   ou reentrega e libera sua promessa, preservando a consistência.
2. O bloqueio afeta liveness. A participante preserva safety mantendo a
   reserva e evitando decidir sem conhecer o resultado durável.
3. Um erro de comunicação deixa a conclusão incerta. A API inclui txId e a
   coordenadora conhecida na resposta 503. O cliente pode consultar
   GET /transferencias/{txId} ou a API de comprovantes, validada pela segunda Lambda.
   A interface orienta consultar antes de repetir. Repetir o mesmo txId na
   mesma coordenadora preserva o resultado e rejeita alteração do pedido.
4. A líder nova coordena pedidos novos. As participações antigas guardam o
   identificador da coordenadora original e perguntam a ela. A recuperação
   ocorre no disco da agência original. Para transferir essa responsabilidade
   a outra líder seria necessário replicar o log de decisões com um protocolo
   que preservasse uma decisão única.

### 9.3 · Observabilidade

1. O crescimento exige retenção. Arquivaria resultados finais após confirmação
   de todos e um prazo que cubra repetições de clientes e mensagens antigas.
   Um registro mínimo do resultado ou uma época continuaria disponível.
   Apagar um COMMIT e responder ABORT por desconhecimento depois disso seria
   perigoso para participantes atrasados.
2. O vetor evidencia que o recebimento de uma promessa ou decisão depende
   de um envio anterior mesmo quando os relógios físicos divergem. Ajuda a
   distinguir concorrência e reentrega de uma inversão aparente causada
   pelo horário de parede. O reinício do vetor permanece uma limitação conhecida.

### 10.4 · Nuvem e serverless

1. gerar-comprovante usa IfNoneMatch no S3 e attribute_not_exists no DynamoDB.
   Em duplicatas confere o hash do comprovante. Uma queda após publicar SNS e
   antes de marcar a outbox pode entregar novamente a mesma transação.
   Além dos testes de contrato, o runtime real da Lambda no LocalStack
   recebeu uma duplicata e preservou ETag, data de alteração e índice.
2. batchItemFailures identifica somente as mensagens que falharam.
   ReportBatchItemFailures está habilitado no mapeamento SQS. Lançar uma
   exceção para todo o lote poderia repetir mensagens já processadas.
3. Foi implementada a outbox como funcionalidade adicional. O registro da
   coordenação inclui a decisão e publicadoNuvem=false no mesmo snapshot.
   Uma tarefa separada publica com timeout curto e marca após confirmação.
   A recuperação também encontra eventos pendentes. A Lambda idempotente
   trata a possível duplicação quando a coordenadora cai após o envio.
4. Os containers mantêm processos, disco e tarefas periódicas de recuperação.
   Serverless facilita disparo por fila e processamento independente do
   comprovante, mas acrescenta limites de duração, partida e reentregas.
   O 2PC depende de promessas e resolução de dúvida por tempo indeterminado,
   incompatíveis com confiar apenas na memória de uma invocação Lambda.
5. IAM, latência, limites, concorrência e cobrança reais podem divergir do
   emulador. O fluxo completo foi executado no LocalStack Hobby: decisão
   publicada no SNS, entrega SQS, Lambda e gravações S3/DynamoDB. A segunda
   Lambda retornou 200 para o comprovante e 404 para txId ausente. Também foi
   conferida falha parcial com batchItemFailures no runtime real.

### Funcionalidade adicional e transparência

A funcionalidade adicional é a outbox durável descrita acima. O teste
test_outbox_reenvia_apos_falha_e_reinicio verifica falha, retorno e publicação
única após confirmação. No ensaio integrado, o LocalStack foi realmente parado;
a transferência concluiu com COMMIT e publicadoNuvem=false. Após o retorno e
a preparação dos recursos do emulador, a outbox publicou sozinha e o comprovante
foi consultado pela API. A evidência adicional é outbox-recuperada.png.

A retomada do emulador Hobby também foi exercitada. Como o emulador pode
perder sua projeção ao reiniciar, preparar_nuvem_sprint4 reconstrói comprovantes
a partir das decisões duráveis, sem repetir movimentações. Na conferência final
havia 40 decisões concluídas e 40 comprovantes, sem reservas nem publicações
pendentes. A segunda preparação reenviou zero eventos.

A regressão em Docker confirmou o fluxo web e Flutter Web, erro 422 visível,
failover no painel, sincronização offline e conflito 409 com saldo real de
R$ 64,00. O consumidor RabbitMQ recebeu duas mensagens com o mesmo identificador
e aplicou um único crédito. JWT ausente, inválido e expirado retornou 401.

Codex (OpenAI) apoiou implementação, revisão, testes, documentação e gravação.
O autor deve revisar e compreender o protocolo antes da apresentação.
O vídeo final mostra Docker, LocalStack e os clientes reais. O Flutter usa
Flutter Web em viewport de celular. Os treze prints exigidos estão na raiz
de evidencias/sprint4/. Os ensaios nativos anteriores foram preservados como
histórico, separados da validação integrada.
