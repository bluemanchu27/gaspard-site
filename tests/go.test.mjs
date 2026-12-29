// node --test tests/go.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import go, { PAGES } from '../netlify/edge-functions/go.js';

const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 26_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.1 Mobile/15E148 Safari/604.1';
async function tap(path, ua = IPHONE, init = {}) {
  const calls = []; const real = globalThis.fetch;
  globalThis.fetch = async (u, o) => { calls.push(JSON.parse(o.body)); if (init.down) throw new Error('down'); return new Response(null, { status: 204 }); };
  const waits = [];
  const res = await go(new Request('https://gaspardandcorealestate.com' + path, { method: init.method || 'GET', headers: { ...(ua ? { 'user-agent': ua } : {}), ...init.headers } }), { waitUntil: (p) => waits.push(p) });
  await Promise.all(waits); globalThis.fetch = real;
  return { status: res.status, to: res.headers.get('location'), calls };
}
test('a person is passed on and counted', async () => {
  assert.deepEqual(await tap('/go/google/abcdefgh23'), { status: 302, to: PAGES.google, calls: [{ p_token: 'abcdefgh23', p_link: 'google' }] });
});
test('previews, bots and prefetches are passed on, not counted', async () => {
  for (const ua of ['Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_1) AppleWebKit/601.2.4 (KHTML, like Gecko) Version/9.0.1 Safari/601.2.4 facebookexternalhit/1.1 Facebot Twitterbot/1.0', 'WhatsApp/2.23', 'Googlebot/2.1', 'curl/8', '']) {
    const r = await tap('/go/sell/abcdefgh23', ua); assert.equal(r.to, PAGES.sell); assert.equal(r.calls.length, 0, ua);
  }
  assert.equal((await tap('/go/sell/abcdefgh23', IPHONE, { method: 'HEAD' })).calls.length, 0);
  assert.equal((await tap('/go/sell/abcdefgh23', IPHONE, { headers: { 'sec-purpose': 'prefetch' } })).calls.length, 0);
});
test('a cut-off or odd link still lands somewhere good', async () => {
  assert.deepEqual(await tap('/go/buyer-guide/abc'), { status: 302, to: PAGES['buyer-guide'], calls: [] });
  for (const p of ['/go/', '/go/nope/abcdefgh23', '/go/constructor/abcdefgh23', '/go/https://evil.example/abcdefgh23']) assert.equal((await tap(p)).to, PAGES.home);
});
test('the CRM being down never shows', async () => { assert.equal((await tap('/go/sell/abcdefgh23', IPHONE, { down: true })).to, PAGES.sell); });
