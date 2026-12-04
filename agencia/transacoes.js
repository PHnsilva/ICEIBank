// Observa transações sem expor o segredo interno na saída.
const base = Number(process.env.PORTA_BASE || 4078);
const hosts = (process.env.AGENCIAS_HOSTS || '127.0.0.1,127.0.0.1,127.0.0.1').split(',');
const token = process.env.TOKEN_INTERNO;
const filtro = process.env.TX_ID || '';
if (!token) {
  console.error('Defina TOKEN_INTERNO no ambiente.');
  process.exitCode = 1;
} else {
  (async () => {
    for (let id = 0; id < 3; id++) {
      console.log(`\n=== Agência ${id} ===`);
      try {
        const resp = await fetch(`http://${hosts[id]}:${base + id}/2pc/transacoes`, {
          headers: {'x-token-interno': token}, signal: AbortSignal.timeout(2000),
        });
        if (!resp.ok) {
          console.log(`HTTP ${resp.status} · confira o token interno`);
          process.exitCode = 1;
          continue;
        }
        const {coordenacoes, participacoes} = await resp.json();
        for (const c of coordenacoes.filter(c => !filtro || c.txId === filtro)) {
          console.log(`[coordenador] ${c.txId} estado=${c.estado} decisao=${c.decisao}`);
        }
        for (const p of participacoes.filter(p => !filtro || p.txId === filtro)) {
          console.log(`[participante] ${p.txId} ${p.operacao.tipo} conta=${p.operacao.idConta} valor=${p.operacao.valor} estado=${p.estado}`);
        }
        if (!coordenacoes.length && !participacoes.length) console.log('(nenhuma transação)');
      } catch {
        console.log('Agência indisponível');
        process.exitCode = 1;
      }
    }
  })().catch(() => { process.exitCode = 1; });
}
