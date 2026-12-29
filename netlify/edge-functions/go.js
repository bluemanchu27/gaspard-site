// Short links from the CRM's Library: /go/<page>/<code>. Passes the visitor straight on to the page, and notes that the
// link was tapped (the code only; nothing about the visitor is sent or kept). If the CRM can't be reached, the visitor
// never notices. Keys match site/js/library.js in the gaspard-crm repo.
const HOME = 'https://gaspardandcorealestate.com/';
export const PAGES = {
  'home-value': HOME + 'home-value/', sell: HOME + 'sell/', buy: HOME + 'buy/', 'buyer-guide': HOME + 'buyer-guide/', areas: HOME + 'areas/',
  google: 'https://search.google.com/local/writereview?placeid=ChIJ-Z020TS7JoYRaQ7Vzrv0plw',
  zillow: 'https://www.zillow.com/reviews/write/?s=X1-ZUyhm42tonp3ih_963mo',
  refer: HOME + 'refer/', checklist: HOME + 'email/5-calls-checklist.pdf', card: HOME + 'email/scott-gaspard.vcf', 'card-client': HOME + 'email/scott-gaspard-client.vcf',
  'gaspard-team': HOME + 'gaspard-team/', home: HOME, market: HOME + 'market/',
};
// Apps that fetch a link to draw its preview picture, search engines and scripts: passed on, never counted.
// iPhone Messages calls itself facebookexternalhit and Twitterbot when it makes a preview.
const NOT_PEOPLE = /bot|crawl|spider|preview|externalhit|facebookcatalog|meta-external|whatsapp|telegram|slack|discord|skype|embedly|scan|fetch|curl|wget|python|java\/|okhttp|go-http|node|axios|headless|lighthouse/i;
const OPEN_URL = 'https://dghhshflvogqxwjkrkev.supabase.co/rest/v1/rpc/crm_library_open';
const KEY = 'sb_publishable_wKfFGZ9t5FrukwN44lZfgg_t0Erc7uh';   // the public (publishable) key, the same one the CRM page carries

export const counts = (req) => req.method === 'GET' && !!req.headers.get('user-agent') && !NOT_PEOPLE.test(req.headers.get('user-agent'))
  && !/prefetch|prerender/i.test(`${req.headers.get('purpose') || ''} ${req.headers.get('sec-purpose') || ''} ${req.headers.get('x-purpose') || ''}`);

export default async function go(req, context) {
  const [, , page = '', code = ''] = new URL(req.url).pathname.split('/');
  const known = Object.hasOwn(PAGES, page);
  if (known && /^[2-9a-hjkmnp-z]{10}$/.test(code) && counts(req)) {
    context.waitUntil(fetch(OPEN_URL, { method: 'POST', headers: { apikey: KEY, 'content-type': 'application/json' },
      body: JSON.stringify({ p_token: code, p_link: page }), signal: AbortSignal.timeout(5000) }).catch(() => {}));
  }
  return new Response(null, { status: 302, headers: { location: known ? PAGES[page] : HOME, 'cache-control': 'no-store', 'x-robots-tag': 'noindex', 'referrer-policy': 'no-referrer' } });
}
export const config = { path: '/go/*' };
