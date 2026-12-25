// Contador da enquete e das reações. Guarda só totais: nenhum dado de quem votou (nem IP, nem cookie).
// Precisa do banco D1 ligado ao projeto do Cloudflare Pages com o nome VOTOS. Sem ele responde 503, e o site esconde a enquete e as reações.
const json=(d,s=200)=>new Response(JSON.stringify(d),{status:s,headers:{'content-type':'application/json; charset=utf-8','cache-control':'no-store'}});
const CHAVE=/^(enquete|pilula):[a-z0-9-]{3,110}$/;
const REACOES=['entendi','saber-mais'];
let pronto=false;
async function banco(env){
  if(!env.VOTOS)return null;
  if(!pronto){await env.VOTOS.prepare('CREATE TABLE IF NOT EXISTS votos(chave TEXT NOT NULL,opcao TEXT NOT NULL,n INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(chave,opcao))').run();pronto=true}
  return env.VOTOS}
async function total(db,c){const r=await db.prepare('SELECT opcao,n FROM votos WHERE chave=?').bind(c).all();return Object.fromEntries((r.results||[]).map(x=>[x.opcao,x.n]))}
export async function onRequestGet({request,env}){
  const db=await banco(env);if(!db)return json({erro:'desligado'},503);
  const c=new URL(request.url).searchParams.get('c')||'';if(!CHAVE.test(c))return json({erro:'chave'},400);
  return json({votos:await total(db,c)})}
export async function onRequestPost({request,env}){
  const db=await banco(env);if(!db)return json({erro:'desligado'},503);
  const url=new URL(request.url);
  if(request.headers.get('origin')!==url.origin)return json({erro:'origem'},403);
  let b;try{b=await request.json()}catch(e){return json({erro:'corpo'},400)}
  const c=String(b.c||''),o=String(b.o||'');if(!CHAVE.test(c))return json({erro:'chave'},400);
  const i=c.indexOf(':'),tipo=c.slice(0,i),id=c.slice(i+1);
  if(tipo==='pilula'){
    if(!REACOES.includes(o))return json({erro:'opcao'},400);
    const p=await env.ASSETS.fetch(new URL('/pilula/'+id,url));if(!p.ok)return json({erro:'pilula'},404);
  }else{
    const e=(await (await env.ASSETS.fetch(new URL('/data/interativo.json',url))).json()).enquete;
    const hoje=new Date().toLocaleDateString('en-CA',{timeZone:'America/Belem'});
    if(!e||e.id!==id||!e.opcoes.some(x=>x[0]===o))return json({erro:'opcao'},400);
    if(e.ate&&e.ate<hoje)return json({erro:'encerrada'},409);
  }
  await db.prepare('INSERT INTO votos(chave,opcao,n) VALUES(?,?,1) ON CONFLICT(chave,opcao) DO UPDATE SET n=n+1').bind(c,o).run();
  return json({votos:await total(db,c)})}
