import http from 'k6/http';
import { check } from 'k6';

// Each virtual user keeps its own cookie jar, so after its first request it
// should stay on one pod. Users alternate between the two dummy tenants.
// whoami prints the pod that answered, so the second check catches a request
// that was moved to another pod.
//
// With RATE set, k6 sends a fixed number of requests per second (constant
// arrival rate), so two proxies can be compared at the same load. Without it,
// VUS users send as fast as they can, which measures the whole machine as much
// as the proxy when everything shares a few CPUs.
const rate = Number(__ENV.RATE || 0);
const duration = __ENV.DURATION || '30s';

export const options = rate
  ? {
      scenarios: {
        fixed_rate: {
          executor: 'constant-arrival-rate',
          rate,
          timeUnit: '1s',
          duration,
          preAllocatedVUs: Number(__ENV.VUS || 50),
          maxVUs: Number(__ENV.VUS || 50) * 4,
        },
      },
      summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
      // k6 clears cookies between iterations unless told not to, which would make
      // every request a first request and never test stickiness.
      noCookiesReset: true,
    }
  : {
      vus: Number(__ENV.VUS || 50),
      duration,
      summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
      noCookiesReset: true,
    };

let firstPod = null; // module state is per virtual user in k6

export default function () {
  const tenant = 901 + (__VU % 2);
  const res = http.get(`${__ENV.BASE}/t/${tenant}/`);
  const m = /Hostname: (\S+)/.exec(res.body || '');
  const pod = m ? m[1] : null;
  if (firstPod === null && pod) firstPod = pod;
  check(res, {
    'status is 200': (r) => r.status === 200,
    'same pod as first request': () => pod !== null && pod === firstPod,
  });
}
