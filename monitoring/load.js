import http from 'k6/http';
import { sleep } from 'k6';
import { Trend } from 'k6/metrics';

const port = __ENV.ATLAS_TEST_PORT === '8766' ? 8766 : 8765;
const mode = __ENV.ATLAS_MODE;
if (!['hybrid', 'adaptive'].includes(mode)) throw new Error('Unknown search mode');
const queries = ['Алматы Қазақстан', 'Қостанай қаласы', 'Sydney Australia',
                 'Токио Япония', 'Кейптаун қаласы', 'Лондон'];
const latency = new Trend('atlas_client_ms', true);
export const options = { maxRedirects: 0, throw: false };

export default function () {
  const q = queries[(__VU - 1 + __ITER) % queries.length];
  const start = Date.now();
  const r = http.get('http://127.0.0.1:' + port + '/search?mode=' + mode +
                     '&k=10&q=' + encodeURIComponent(q), { timeout: '8s' });
  const elapsed = Date.now() - start;
  let outcome = 'transport';
  if (r.status === 200) {
    outcome = 'invalid';
    try {
      const hits = r.json('results');
      if (Array.isArray(hits) && hits.length && hits[0].url) {
        outcome = r.json('fallback') ? 'fallback' : r.json('cache') === 'hit' ? 'hit' : hits.some(h => h.logit !== undefined) ? 'scored' : 'retained';
      }
    } catch (_) { /* Count malformed responses as failures. */ }
  } else if (r.status) {
    outcome = r.status === 503 && r.body.includes('Reranker busy') ? 'busy' : 'http_' + r.status;
  }
  latency.add(elapsed, { outcome });
  sleep(0.25);
}
