# Trechos reais dos cinco cenários

Execução de 06/12/2026, com SNS ativo. Horários dos logs em UTC; os JSON de resultados usam horário local.

## Cenário 1

```jsonl
{"agencia": "agencia-2", "tipo": "2PC_DECISAO_ABORT", "timestampVetorial": [51, 35, 114], "horaParede": "2026-12-06T23:00:37.726449Z", "detalhes": {"txId": "s4-20261206-200027-cenario-1"}}
{"agencia": "agencia-2", "tipo": "2PC_CONCLUIDA", "timestampVetorial": [54, 38, 125], "horaParede": "2026-12-06T23:00:44.926723Z", "detalhes": {"txId": "s4-20261206-200027-cenario-1", "decisao": "ABORT"}}
```

## Cenário 2

```jsonl
{"agencia": "agencia-0", "tipo": "2PC_VOTO_SIM", "timestampVetorial": [58, 41, 135], "horaParede": "2026-12-06T23:00:50.470712Z", "detalhes": {"txId": "s4-20261206-200027-cenario-2", "operacao": {"tipo": "DEBITO", "idConta": 324081, "valor": "10.00"}, "motivo": null}}
{"agencia": "agencia-2", "tipo": "2PC_DECISAO_ABORT", "timestampVetorial": [54, 46, 139], "horaParede": "2026-12-06T23:00:50.526810Z", "detalhes": {"txId": "s4-20261206-200027-cenario-2"}}
{"agencia": "agencia-0", "tipo": "2PC_RESOLVIDA_POR_CONSULTA", "timestampVetorial": [5, 0, 0], "horaParede": "2026-12-06T23:00:52.889972Z", "detalhes": {"txId": "s4-20261206-200027-cenario-2", "decisao": "ABORT"}}
```

## Cenário 3

```jsonl
{"agencia": "agencia-0", "tipo": "2PC_VOTO_SIM", "timestampVetorial": [68, 64, 162], "horaParede": "2026-12-06T23:01:09.612258Z", "detalhes": {"txId": "s4-20261206-200027-cenario-3", "operacao": {"tipo": "DEBITO", "idConta": 324081, "valor": "10.00"}, "motivo": null}}
{"agencia": "agencia-2", "tipo": "2PC_ABORTO_PRESUMIDO", "timestampVetorial": [0, 0, 1], "horaParede": "2026-12-06T23:01:12.354793Z", "detalhes": {"txId": "s4-20261206-200027-cenario-3"}}
{"agencia": "agencia-2", "tipo": "2PC_CONCLUIDA", "timestampVetorial": [78, 80, 166], "horaParede": "2026-12-06T23:01:12.723496Z", "detalhes": {"txId": "s4-20261206-200027-cenario-3", "decisao": "ABORT"}}
```

## Cenário 4

```jsonl
{"agencia": "agencia-2", "tipo": "2PC_DECISAO_COMMIT", "timestampVetorial": [96, 107, 167], "horaParede": "2026-12-06T23:01:31.839794Z", "detalhes": {"txId": "s4-20261206-200027-cenario-4"}}
{"agencia": "agencia-2", "tipo": "2PC_CONCLUIDA", "timestampVetorial": [106, 123, 168], "horaParede": "2026-12-06T23:01:35.513886Z", "detalhes": {"txId": "s4-20261206-200027-cenario-4", "decisao": "COMMIT"}}
```

## Cenário 5

```jsonl
{"agencia": "agencia-1", "tipo": "2PC_BLOQUEADA_AGUARDANDO_COORDENADOR", "timestampVetorial": [126, 150, 166], "horaParede": "2026-12-06T23:01:56.752108Z", "detalhes": {"txId": "s4-20261206-200027-cenario-5", "coordenador": 2}}
{"agencia": "agencia-2", "tipo": "2PC_ABORTO_PRESUMIDO", "timestampVetorial": [0, 0, 1], "horaParede": "2026-12-06T23:02:08.867936Z", "detalhes": {"txId": "s4-20261206-200027-cenario-5"}}
{"agencia": "agencia-2", "tipo": "2PC_CONCLUIDA", "timestampVetorial": [133, 161, 170], "horaParede": "2026-12-06T23:02:09.571639Z", "detalhes": {"txId": "s4-20261206-200027-cenario-5", "decisao": "ABORT"}}
```

Resultados completos em [docker.json](docker.json); todos os eventos deste ensaio em [eventos.jsonl](eventos.jsonl). A soma permaneceu R$ 400,00 após estabilização de cada cenário, sem reservas após recuperação. Durante o cenário 5 houve reserva de R$ 50,00 e saque recusado com HTTP 422.
