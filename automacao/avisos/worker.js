// Marco Zero · sino de avisos (Web Push), em Cloudflare Worker + D1.
// - Guarda só o endereço de aviso de cada aparelho (nada de nome ou e-mail).
// - A chave de assinatura é criada aqui na primeira vez e fica só no D1 desta conta.
// - O aviso vai sem conteúdo; o aparelho busca o texto em POST /avisos/ler.
// - No máximo 2 avisos por dia: um das pílulas e um de vídeo novo.
const SITE = 'https://marcozeronews.com.br';
const CONTATO = 'mailto:marcozeroonews@gmail.com';
const LOTE = 40;            // plano grátis: até 50 chamadas externas por execução
const MAX_APARELHOS = 50000;
const SERVICOS = [/^fcm\.googleapis\.com$/, /^updates\.push\.services\.mozilla\.com$/, /\.push\.apple\.com$/, /\.notify\.windows\.com$/];

const b64u = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const txt = s => new TextEncoder().encode(s);
const json = (o, status = 200, extra = {}) => new Response(JSON.stringify(o), { status, headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', ...extra } });
const log = o => console.log(JSON.stringify(o));

export function enderecoValido(u) {
  if (typeof u !== 'string' || u.length > 1000) return null;
  try { const x = new URL(u); return x.protocol === 'https:' && !x.port && !x.username && SERVICOS.some(r => r.test(x.hostname)) ? x.href : null; } catch { return null; }
}
async function corpo(req) {
  if (Number(req.headers.get('Content-Length') || 0) > 2048) return {};
  const t = await req.text();
  if (t.length > 2048) return {};
  try { const o = JSON.parse(t); return o && typeof o === 'object' ? o : {}; } catch { return {}; }
}
const lerCfg = async (db, k) => (await db.prepare('SELECT valor FROM config WHERE chave = ?').bind(k).first())?.valor ?? null;
const gravaCfg = (db, k, v) => db.prepare('INSERT INTO config (chave, valor) VALUES (?1, ?2) ON CONFLICT (chave) DO UPDATE SET valor = ?2').bind(k, v).run();

async function chaves(db) {
  let v = await lerCfg(db, 'vapid');
  if (!v) {
    const par = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
    const novo = JSON.stringify({ pub: b64u(await crypto.subtle.exportKey('raw', par.publicKey)), jwk: await crypto.subtle.exportKey('jwk', par.privateKey) });
    await db.prepare('INSERT OR IGNORE INTO config (chave, valor) VALUES (?, ?)').bind('vapid', novo).run();
    v = await lerCfg(db, 'vapid');           // se duas criarem ao mesmo tempo, vale a primeira
  }
  return JSON.parse(v);
}
async function assinador(db) {
  const { pub, jwk } = await chaves(db);
  const k = await crypto.subtle.importKey('jwk', jwk, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign']);
  const prontos = new Map();
  return aud => {
    if (!prontos.has(aud)) prontos.set(aud, (async () => {
      const c = b64u(txt('{"typ":"JWT","alg":"ES256"}')) + '.' + b64u(txt(JSON.stringify({ aud, exp: Math.floor(Date.now() / 1000) + 43200, sub: CONTATO })));
      return `vapid t=${c}.${b64u(await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, k, txt(c)))}, k=${pub}`;
    })());
    return prontos.get(aud);
  };
}
async function avisa(url, assina) {
  const r = await fetch(url, { method: 'POST', redirect: 'manual', headers: { Authorization: await assina(new URL(url).origin), TTL: '43200', Urgency: 'normal', 'Content-Length': '0' } });
  await r.body?.cancel();
  return r.status;
}

const PADRAO = { titulo: 'Marco Zero', texto: 'Tem novidade no site.', url: SITE + '/', tag: 'marco-zero' };

async function rotas(req, env, ctx) {
  const u = new URL(req.url), p = u.pathname.replace(/\/+$/, ''), db = env.DB;
  if (req.method === 'GET' && p === '/avisos/chave') return json({ chave: (await chaves(db)).pub });
  if (req.method !== 'POST') return json({ erro: 'não encontrado' }, 404);
  // a página chama do próprio site; o Service Worker também manda Origin nos POST
  if (req.headers.get('Origin') !== SITE) return json({ erro: 'origem não permitida' }, 403);
  const end = enderecoValido((await corpo(req)).endereco);
  if (!end) return json({ erro: 'endereço inválido' }, 400);

  if (p === '/avisos/ligar') {
    const { n } = await db.prepare('SELECT COUNT(*) AS n FROM aparelhos').first();
    if (n >= MAX_APARELHOS) return json({ erro: 'lista cheia' }, 503);
    await db.prepare('INSERT INTO aparelhos (endereco, criado, boasvindas) VALUES (?1, ?2, 1) ON CONFLICT (endereco) DO UPDATE SET boasvindas = 1').bind(end, new Date().toISOString().slice(0, 10)).run();
    ctx.waitUntil((async () => { const s = await avisa(end, await assinador(db)); log({ evento: 'boas-vindas', status: s }); if (s === 404 || s === 410) await db.prepare('DELETE FROM aparelhos WHERE endereco = ?').bind(end).run(); })().catch(e => console.error(JSON.stringify({ evento: 'boas-vindas', erro: String(e) }))));
    return json({ ok: true });
  }
  if (p === '/avisos/desligar') { await db.prepare('DELETE FROM aparelhos WHERE endereco = ?').bind(end).run(); return json({ ok: true }); }
  if (p === '/avisos/ler') {
    const a = await db.prepare('SELECT boasvindas FROM aparelhos WHERE endereco = ?').bind(end).first();
    if (a?.boasvindas) {
      await db.prepare('UPDATE aparelhos SET boasvindas = 0 WHERE endereco = ?').bind(end).run();
      return json({ titulo: 'Avisos ligados 🔔', texto: 'Você recebe até dois avisos por dia: pílulas e vídeo novo.', url: SITE + '/', tag: 'boas-vindas' });
    }
    const c = await lerCfg(db, 'atual');
    return json(c ? JSON.parse(c) : PADRAO);
  }
  return json({ erro: 'não encontrado' }, 404);
}

export const horaBelem = (d = new Date()) => { const x = new Date(d.getTime() - 3 * 3600e3).toISOString(); return { dia: x.slice(0, 10), hora: Number(x.slice(11, 13)) }; };

export async function rotina(env, agora = new Date()) {
  const db = env.DB, { dia, hora } = horaBelem(agora);
  // 1. Se há um envio em andamento, continua de onde parou.
  let camp = JSON.parse((await lerCfg(db, 'campanha')) || 'null');
  if (!camp) {
    if (hora < 7 || hora >= 22) return 'fora do horário';
    const pega = async f => { const r = await fetch(`${SITE}/data/${f}.json`, { headers: { 'Cache-Control': 'no-cache' } }); if (!r.ok) { await r.body?.cancel(); return []; } return r.json(); };
    const [pil, vid] = await Promise.all([pega('fechamentos'), pega('videos')]);
    const visto = JSON.parse((await lerCfg(db, 'visto')) || 'null');
    const hj = { pilulas: pil[0]?.data || '', video: vid[0]?.id || '' };
    if (!visto) { await gravaCfg(db, 'visto', JSON.stringify({ ...hj, dias: {} })); return 'primeira leitura'; }
    const f = pil[0], v = vid[0], dias = visto.dias || {};
    if (hj.pilulas && hj.pilulas > visto.pilulas && dias.pilulas !== dia) {
      const t = (f.pilulas || []).map(x => x.titulo).filter(Boolean), n = t.length - 1;
      camp = { tipo: 'pilulas', aviso: { titulo: f.edicao ? `${f.edicao.titulo} no ar` : 'As pílulas do dia estão no ar', texto: (t[0] || 'Veja as notícias do dia.') + (n > 0 ? ` E mais ${n}.` : ''), url: `${SITE}/dia/${f.data}.html`, tag: 'pilulas' } };
    } else if (hj.video && hj.video !== visto.video && dias.video !== dia) {
      camp = { tipo: 'video', aviso: { titulo: 'Vídeo novo no Marco Zero', texto: v.titulo, url: `${SITE}/?v=${encodeURIComponent(v.id)}`, tag: 'video' } };
    }
    if (!camp) return 'sem novidade';
    camp.ultimo = 0; camp.ok = 0; camp.fora = 0;
    const novoVisto = { ...visto, dias: { ...dias, [camp.tipo]: dia }, [camp.tipo]: hj[camp.tipo] };
    // grava antes de enviar: se algo falhar no meio, ninguém recebe duas vezes
    await db.batch([
      db.prepare('INSERT INTO config (chave, valor) VALUES (?1, ?2) ON CONFLICT (chave) DO UPDATE SET valor = ?2').bind('visto', JSON.stringify(novoVisto)),
      db.prepare('INSERT INTO config (chave, valor) VALUES (?1, ?2) ON CONFLICT (chave) DO UPDATE SET valor = ?2').bind('atual', JSON.stringify(camp.aviso)),
      db.prepare('INSERT INTO config (chave, valor) VALUES (?1, ?2) ON CONFLICT (chave) DO UPDATE SET valor = ?2').bind('campanha', JSON.stringify(camp)),
    ]);
  }
  // 2. Envia um lote.
  const { results } = await db.prepare('SELECT id, endereco FROM aparelhos WHERE id > ? ORDER BY id LIMIT ?').bind(camp.ultimo, LOTE).all();
  if (results.length) {
    camp.ultimo = results[results.length - 1].id;
    await gravaCfg(db, 'campanha', JSON.stringify(camp));
    const assina = await assinador(db), mortos = [];
    const st = await Promise.allSettled(results.map(a => avisa(a.endereco, assina)));
    st.forEach((s, i) => { if (s.status !== 'fulfilled') return; if (s.value === 404 || s.value === 410) mortos.push(results[i].id); else if (s.value >= 200 && s.value < 300) camp.ok++; else log({ evento: 'recusado', status: s.value }); });
    camp.fora += mortos.length;
    if (mortos.length) await db.prepare(`DELETE FROM aparelhos WHERE id IN (${mortos.map(() => '?').join(',')})`).bind(...mortos).run();
  }
  if (results.length < LOTE) { await db.prepare("DELETE FROM config WHERE chave = 'campanha'").run(); log({ evento: 'envio concluído', tipo: camp.tipo, entregues: camp.ok, removidos: camp.fora }); return 'concluído'; }
  await gravaCfg(db, 'campanha', JSON.stringify(camp));
  return 'continua';
}

export default {
  async fetch(req, env, ctx) { try { return await rotas(req, env, ctx); } catch (e) { console.error(JSON.stringify({ evento: 'erro', erro: String(e) })); return json({ erro: 'falha temporária' }, 500); } },
  async scheduled(_c, env) { log({ evento: 'rotina', resultado: await rotina(env) }); },
};
