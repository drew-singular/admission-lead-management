/**
 * K6 Concurrency Test: 100 concurrent requests claim the SAME lead.
 *
 * Purpose: Prove that only 1 request succeeds and the other 99 fail
 * with a 409 (LEAD_ALREADY_CLAIMED / QUOTA_EXCEEDED) or similar.
 *
 * Usage:
 *   k6 run k6-test/claim-test.js
 *
 * Prerequisites:
 *   - Docker Compose is up and running
 *   - At least one lead exists in the pool (seeded automatically)
 */

import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter, Trend, Rate } from 'k6/metrics';

// --- Custom metrics ---
const successClaims = new Counter('successful_claims');   // Should be exactly 1
const failedClaims = new Counter('failed_claims');         // Should be 99
const claimDuration = new Trend('claim_duration_ms');
const response200 = new Rate('responses_200');
const response409 = new Rate('responses_409');
const response429 = new Rate('responses_429');

// --- Test configuration ---
export const options = {
  // 100 virtual users all starting at the same time
  scenarios: {
    concurrent_claim: {
      executor: 'constant-vus',
      vus: 100,
      duration: '15s',        // Give enough time for all to fire
      exec: 'claimLead',
    },
  },
  thresholds: {
    // THE KEY ASSERTION: only ONE successful claim across all VUs
    'successful_claims': ['count===1'],
    // All requests should complete within 2 seconds
    'claim_duration_ms': ['p(95)<2000'],
  },
};

// --- Shared test data (loaded once) ---
const API_BASE = __ENV.API_BASE || 'http://localhost:8000/api';

// Sales user credentials (from seed data)
const SALES_USERS = [
  { email: 'sales1@test.com', password: 'sales123' },
  { email: 'sales2@test.com', password: 'sales123' },
  { email: 'sales3@test.com', password: 'sales123' },
];

// We'll store tokens after setup
let tokens = [];
let targetLeadId = null;

// --- Setup: Login as all sales users, find a pool lead ---
export function setup() {
  console.log('=== SETUP: Logging in users and finding pool lead ===');

  // 1. Login as each sales user to get tokens
  for (const user of SALES_USERS) {
    const loginRes = http.post(`${API_BASE}/auth/login`, JSON.stringify(user), {
      headers: { 'Content-Type': 'application/json' },
    });

    check(loginRes, {
      [`login_${user.email}`]: (r) => r.status === 200,
    });

    if (loginRes.status === 200) {
      const body = JSON.parse(loginRes.body);
      tokens.push({
        email: user.email,
        token: body.access_token,
        userId: body.user.id,
      });
      console.log(`  ✓ Logged in as ${user.email}`);
    } else {
      console.error(`  ✗ Failed to login as ${user.email}: ${loginRes.status}`);
    }
  }

  // 2. Get pool leads to find a target
  const poolRes = http.get(`${API_BASE}/leads/pool?page=1&size=1`, {
    headers: { 'Authorization': `Bearer ${tokens[0].token}` },
  });

  check(poolRes, { 'get_pool': (r) => r.status === 200 });

  if (poolRes.status === 200) {
    const poolData = JSON.parse(poolRes.body);
    if (poolData.items && poolData.items.length > 0) {
      targetLeadId = poolData.items[0].id;
      console.log(`  ✓ Found target lead: ${targetLeadId} (${poolData.items[0].parent_name})`);
    } else {
      console.error('  ✗ No leads in pool! Make sure seed data is loaded.');
    }
  }

  console.log(`  Tokens collected: ${tokens.length}`);
  console.log(`  Total pool leads available: ${JSON.parse(poolRes.body).total || 0}`);
  console.log('=== SETUP COMPLETE ===');

  return {
    tokens: tokens.map(t => t.token),
    targetLeadId: targetLeadId,
  };
}

// --- Main test: Each VU tries to claim the same lead ---
export function claimLead(data) {
  if (!data.targetLeadId) {
    console.error('No target lead found — skipping test');
    return;
  }

  // Distribute VUs across available tokens (round-robin)
  const tokenIndex = __VU % data.tokens.length;
  const token = data.tokens[tokenIndex];

  // Generate a UNIQUE idempotency key per VU
  const idemKey = `${__VU}-${__ITER}-${Date.now()}`;

  const startTime = Date.now();

  const res = http.post(
    `${API_BASE}/leads/${data.targetLeadId}/claim`,
    null,  // No body needed
    {
      headers: {
        'Authorization': `Bearer ${token}`,
        'Idempotency-Key': idemKey,
        'Content-Type': 'application/json',
      },
    },
  );

  const duration = Date.now() - startTime;
  claimDuration.add(duration);

  // Track response codes
  response200.add(res.status === 200);
  response409.add(res.status === 409);
  response429.add(res.status === 429);

  // Count successes vs failures
  if (res.status === 200) {
    successClaims.add(1);
    const body = JSON.parse(res.body);
    console.log(`  ✓ VU ${__VU}: CLAIM SUCCESS — ${body.message}`);
  } else if (res.status === 409) {
    failedClaims.add(1);
    const body = JSON.parse(res.body);
    console.log(`  ✗ VU ${__VU}: CONFLICT — ${body.code}: ${body.message}`);
  } else if (res.status === 429) {
    failedClaims.add(1);
    console.log(`  ⚠ VU ${__VU}: RATE LIMITED (429)`);
  } else {
    failedClaims.add(1);
    console.log(`  ? VU ${__VU}: HTTP ${res.status}`);
  }

  // Assertions per-request
  check(res, {
    'status is 200 or 409': (r) => r.status === 200 || r.status === 409,
    'response has valid body': (r) => {
      try {
        const b = JSON.parse(r.body);
        return b.code !== undefined || b.success !== undefined;
      } catch {
        return false;
      }
    },
  });

  // Small sleep to stagger requests slightly (avoid 429s from rate limiter)
  sleep(0.05);
}

// --- Teardown: Summary ---
export function teardown(data) {
  console.log('');
  console.log('========================================');
  console.log('  CONCURRENT CLAIM TEST RESULTS');
  console.log('========================================');
  console.log(`  Target lead ID: ${data.targetLeadId}`);
  console.log(`  Successful claims: ${successClaims.value || 0}`);
  console.log(`  Failed claims:     ${failedClaims.value || 0}`);
  console.log('');
  if ((successClaims.value || 0) === 1) {
    console.log('  ✅ PASS: Exactly 1 claim succeeded');
    console.log('  ✅ Concurrency control is working correctly');
  } else {
    console.log(`  ❌ FAIL: Expected 1 success, got ${successClaims.value || 0}`);
    console.log('  ❌ Concurrency control has a bug!');
  }
  console.log('========================================');
}

// --- Handle summary at end ---
export function handleSummary(data) {
  const successful = data.metrics.successful_claims?.values?.count || 0;
  const failed = data.metrics.failed_claims?.values?.count || 0;

  const summary = {
    timestamp: new Date().toISOString(),
    target: 'POST /api/leads/{id}/claim',
    concurrency: '100 VUs',
    result: successful === 1 ? 'PASS' : 'FAIL',
    successful_claims: successful,
    failed_claims: failed,
    total_requests: successful + failed,
    p95_duration_ms: data.metrics.claim_duration_ms?.values?.['p(95)'] || 0,
    response_codes: {
      '200': data.metrics.responses_200?.values?.count || 0,
      '409': data.metrics.responses_409?.values?.count || 0,
      '429': data.metrics.responses_429?.values?.count || 0,
    },
  };

  return {
    'stdout': `\n=== CLAIM CONCURRENCY TEST ===\n` +
      `Result: ${summary.result}\n` +
      `Successful: ${summary.successful_claims}\n` +
      `Failed: ${summary.failed_claims}\n` +
      `Target: ${summary.target}\n` +
      '==============================\n',
    'k6-test/results.json': JSON.stringify(summary, null, 2),
  };
}
