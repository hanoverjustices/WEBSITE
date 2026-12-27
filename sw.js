self.addEventListener('fetch', event => {
  if (event.request.mode !== 'navigate') return;
  event.respondWith(fetch(event.request).catch(() => new Response(
    '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Hanover JPA</title><h1>You are offline</h1><p>Reconnect to open Hanover JPA.</p><button onclick="location.reload()">Try again</button>',
    {headers:{'Content-Type':'text/html; charset=utf-8'}}
  )));
});