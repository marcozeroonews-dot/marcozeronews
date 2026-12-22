/* Marco Zero: sino de avisos. Só cuida das notificações; não guarda páginas nem mexe no carregamento do site. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
const pede = (rota, endereco) => fetch('/avisos/' + rota, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ endereco }) });
self.addEventListener('push', e => e.waitUntil((async () => {
  let a = { titulo: 'Marco Zero', texto: 'Tem novidade no site.', url: '/', tag: 'marco-zero' };
  try { const s = await self.registration.pushManager.getSubscription(); const r = s && await pede('ler', s.endpoint); if (r && r.ok) a = await r.json(); } catch (x) {}
  await self.registration.showNotification(a.titulo, { body: a.texto, tag: a.tag, lang: 'pt-BR', icon: '/icones/icone-192.png', badge: '/icones/selo-96.png', data: { url: a.url } });
})()));
self.addEventListener('notificationclick', e => {
  e.notification.close();
  let u = new URL((e.notification.data || {}).url || '/', self.location.origin);
  if (u.origin !== self.location.origin) u = new URL('/', self.location.origin);
  e.waitUntil(self.clients.openWindow(u.href));
});
/* O navegador às vezes troca o endereço do aparelho: troca na lista também. */
self.addEventListener('pushsubscriptionchange', e => e.waitUntil((async () => {
  const velha = e.oldSubscription, nova = e.newSubscription || (velha && await self.registration.pushManager.subscribe(velha.options));
  if (velha) await pede('desligar', velha.endpoint);
  if (nova) await pede('ligar', nova.endpoint);
})()));
