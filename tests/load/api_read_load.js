import http from "k6/http";
import { check, sleep } from "k6";

const baseUrl = __ENV.API_BASE_URL;
const token = __ENV.ACCESS_TOKEN;
const offeringId = __ENV.OFFERING_ID;

if (!baseUrl || !token || !offeringId) {
  throw new Error("Set API_BASE_URL, ACCESS_TOKEN and OFFERING_ID for a staging load test.");
}

export const options = {
  scenarios: {
    offering_reads: {
      executor: "constant-vus",
      vus: Number(__ENV.VUS || 10),
      duration: __ENV.DURATION || "5m",
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<300", "p(99)<750"],
  },
};

export default function () {
  const response = http.get(
    `${baseUrl}/v1/offerings/${encodeURIComponent(offeringId)}`,
    { headers: { Authorization: `Bearer ${token}` } },
  );
  check(response, {
    "snapshot returns 200": (r) => r.status === 200,
    "response has request ID": (r) => Boolean(r.headers["X-Request-Id"]),
  });
  sleep(1);
}
