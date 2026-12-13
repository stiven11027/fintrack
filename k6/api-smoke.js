import http from 'k6/http';
import { check, sleep } from 'k6';

const baseUrl = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const email = __ENV.DEMO_EMAIL || 'demo@fintrack.app';
const password = __ENV.DEMO_PASSWORD || 'Demo1234!';

export const options = {
  vus: Number(__ENV.VUS || 1),
  duration: __ENV.DURATION || '10s',
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<1000'],
  },
};

export default function () {
  const health = http.get(`${baseUrl}/health`);
  check(health, { 'health responds 200': (response) => response.status === 200 });

  const login = http.post(
    `${baseUrl}/api/v1/auth/login`,
    JSON.stringify({ email, password }),
    { headers: { 'Content-Type': 'application/json' } },
  );
  check(login, {
    'login responds 200': (response) => response.status === 200,
    'login returns access token': (response) => Boolean(response.json('access_token')),
  });

  if (login.status === 200) {
    const token = login.json('access_token');
    const summary = http.get(`${baseUrl}/api/v1/dashboard/summary`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    check(summary, {
      'dashboard responds 200': (response) => response.status === 200,
      'dashboard has available balance': (response) => response.json('available_balance') !== undefined,
    });
  }
  sleep(1);
}
