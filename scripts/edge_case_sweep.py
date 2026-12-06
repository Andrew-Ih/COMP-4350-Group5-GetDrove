"""Edge and error case sweep (#193): tries to break every public endpoint through the gateway.

Reads the five OpenAPI contracts in contracts/openapi/ and, for every public endpoint, sends
what a careless or hostile client would: no token, a garbage token, a forged token, IDs that
aren't UUIDs, IDs that don't exist, bodies that aren't JSON, empty bodies and wrong types.
Then it runs the hand-written cases in STATE_CASES: the wrong user, the wrong state, and
the gateway's internal routes.

Every answer must be:
- the status the case expects, and one the contract documents for that endpoint;
- Problem Details (application/problem+json) with a `code`, whose `status` matches;
- never a 5xx, except a documented 503 (Stripe isn't configured locally);
- free of anything internal: tracebacks, SQL, file paths.

It logs in as its own copies of the demo people (getdrove.sweep.*, password in
SWEEP_PASSWORD), so the demo data is left alone. docs/testing/edge-case-sweep.md says how to
create them in the local stack once; then:

    uv run python scripts/edge_case_sweep.py --markdown docs/testing/edge-case-sweep-results.md

It prints each failure and a summary, and with --markdown writes the per-endpoint checklist.
Exit code 1 if anything failed. It only changes the sweep people's own data (trips it posts
and then cancels), so it can be run again. Never run it against the live site: it logs in
more often than the live site's rate limit allows (#190), and it posts trips.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent
SERVICES = ("accounts", "trips", "routing", "payments", "notifications")
# The only hosts the sweep runs against: the local stack.
LOCAL_HOSTS = {"localhost", "127.0.0.1"}
# Statuses a service may answer that its contract doesn't list for every endpoint.
ALWAYS_ALLOWED = {429}
# Text that must never reach a client: it means an internal error leaked out.
LEAKS = re.compile(
    r"Traceback|File \"/|sqlalchemy|asyncpg|psycopg|SELECT .* FROM|INSERT INTO|"
    r"pydantic_core|starlette\.|site-packages",
    re.IGNORECASE,
)
# The sweep logs in as its own copies of the demo people, so the real demo data is untouched.
PEOPLE = "getdrove.sweep.{}@myumanitoba.ca"


# ------------------------------------------------------------------------------- results


@dataclass
class Outcome:
    endpoint: str  # "POST /api/trips/{trip_id}/cancel"
    case: str
    ok: bool
    detail: str = ""
    not_built: bool = False  # answered 501: a stub whose issue is still open


# Endpoints in the contract that answer 501 until their issue is done. A 501 from one of these
# is reported as "not built yet", not as a failure; from anything else it's a failure.
NOT_BUILT = {
    "POST /api/trips/{trip_id}/share": "#79",
    "GET /api/trips/shared/{token}": "#79",
    "PUT /api/accounts/blocks/{user_id}": "#173",
    "DELETE /api/accounts/blocks/{user_id}": "#173",
    "GET /api/accounts/blocks": "#173",
    "POST /api/accounts/reports": "#173",
}


@dataclass
class Report:
    outcomes: list[Outcome] = field(default_factory=list)

    def add(self, endpoint: str, case: str, problems: list[str]) -> None:
        if endpoint in NOT_BUILT and any("got 501" in p for p in problems):
            detail = f"not built yet ({NOT_BUILT[endpoint]})"
            self.outcomes.append(Outcome(endpoint, case, True, detail, not_built=True))
            return
        self.outcomes.append(Outcome(endpoint, case, not problems, "; ".join(problems)))

    @property
    def failures(self) -> list[Outcome]:
        return [o for o in self.outcomes if not o.ok]

    @property
    def not_built(self) -> list[Outcome]:
        return [o for o in self.outcomes if o.not_built]


# ------------------------------------------------------------------------------- contract


@dataclass(frozen=True)
class Endpoint:
    service: str
    method: str
    path: str  # as in the contract, without the /api/<service> prefix
    operation: dict[str, Any]

    @property
    def documented(self) -> set[int]:
        return {int(s) for s in self.operation.get("responses", {}) if s.isdigit()}

    @property
    def needs_login(self) -> bool:
        return bool(self.operation.get("security"))

    @property
    def body_type(self) -> str | None:
        content = self.operation.get("requestBody", {}).get("content", {})
        return next(iter(content), None)

    @property
    def name(self) -> str:
        return f"{self.method.upper()} /api/{self.service}{self.path}"

    def url(self, **values: str) -> str:
        path = self.path
        for key, value in values.items():
            path = path.replace("{" + key + "}", value)
        return f"/api/{self.service}{path}"

    @property
    def path_params(self) -> list[str]:
        return re.findall(r"{(\w+)}", self.path)


def load_endpoints() -> list[Endpoint]:
    endpoints = []
    for service in SERVICES:
        spec = json.loads((ROOT / "contracts" / "openapi" / f"{service}.json").read_text("utf-8"))
        for path, operations in spec["paths"].items():
            if path.startswith("/internal") or path == "/health":
                continue  # not public: the gateway doesn't route /internal (checked below)
            for method, operation in operations.items():
                if method in ("get", "post", "put", "patch", "delete"):
                    endpoints.append(Endpoint(service, method, path, operation))
    return endpoints


# ------------------------------------------------------------------------------- checking


def check(
    response: httpx.Response,
    expected: Iterable[int],
    *,
    endpoint: Endpoint | None = None,
    code: str | None = None,
) -> list[str]:
    """What's wrong with a response, or nothing."""
    expected = set(expected)
    problems = []
    status = response.status_code
    if status not in expected:
        problems.append(f"expected {sorted(expected)}, got {status}")
    if endpoint is not None and status not in endpoint.documented | ALWAYS_ALLOWED:
        problems.append(f"{status} isn't in the contract ({sorted(endpoint.documented)})")
    if status >= 500 and not (status == 503 and endpoint and 503 in endpoint.documented):
        problems.append(f"server error {status}")
    if LEAKS.search(response.text):
        problems.append("internal details in the response")
    if status >= 400:
        problems += _problem_details(response, status)
        if code is not None and _json(response).get("code") != code:
            problems.append(f"expected code {code}, got {_json(response).get('code')}")
    return problems


def _problem_details(response: httpx.Response, status: int) -> list[str]:
    problems = []
    if not response.headers.get("content-type", "").startswith("application/problem+json"):
        problems.append(f"not Problem Details ({response.headers.get('content-type')})")
    body = _json(response)
    if not body.get("code"):
        problems.append("no code")
    if body and body.get("status") != status:
        problems.append(f"body status {body.get('status')} != {status}")
    return problems


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


# ------------------------------------------------------------------------------- tokens


def forged_tokens(real: str) -> dict[str, str]:
    """Tokens a server must refuse: garbage, a tampered signature, alg none, another sub."""
    header, payload, signature = real.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))

    def encode(data: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    other = encode({**claims, "sub": str(uuid.uuid4())})
    later = encode({**claims, "exp": int((datetime.now(UTC) + timedelta(days=30)).timestamp())})
    flipped = signature[:-2] + ("AA" if not signature.endswith("AA") else "BB")
    return {
        "garbage token": "not-a-token",
        "tampered signature": f"{header}.{payload}.{flipped}",
        "alg none": f"{encode({'alg': 'none', 'typ': 'JWT'})}.{payload}.",
        "another user's ID under the same signature": f"{header}.{other}.{signature}",
        "a later expiry under the same signature": f"{header}.{later}.{signature}",
    }


# ------------------------------------------------------------------------------- the sweep


class Sweep:
    def __init__(self, client: httpx.Client, password: str) -> None:
        self.client = client
        self.password = password
        self.report = Report()
        self._tokens: dict[str, str] = {}
        self._ids: dict[str, str] = {}

    # -- people

    def token(self, who: str) -> str:
        if who not in self._tokens:
            response = self.client.post(
                "/api/accounts/auth/login",
                json={"email": PEOPLE.format(who), "password": self.password},
            )
            if response.status_code != 200:
                raise SystemExit(
                    f"couldn't log in as {who} ({response.status_code}): create the sweep "
                    "people first (docs/testing/edge-case-sweep.md) with the same SWEEP_PASSWORD"
                )
            self._tokens[who] = response.json()["accessToken"]
        return self._tokens[who]

    def auth(self, who: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token(who)}"}

    def user_id(self, who: str) -> str:
        if who not in self._ids:
            self._ids[who] = self.client.get("/api/accounts/me", headers=self.auth(who)).json()[
                "id"
            ]
        return self._ids[who]

    def send(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        return self.client.request(method.upper(), url, **kwargs)

    # -- generic cases, for every public endpoint

    def generic(self, endpoint: Endpoint) -> None:
        unknown = {p: str(uuid.uuid4()) for p in endpoint.path_params}
        unknown |= {p: v for p, v in _special_values().items() if p in unknown}
        url = endpoint.url(**unknown)
        body = _body_for(endpoint)

        if endpoint.needs_login:
            response = self.send(endpoint.method, url, **body)
            self.report.add(endpoint.name, "no token", check(response, {401}, endpoint=endpoint))
            for case, token in forged_tokens(self.token("noah")).items():
                headers = {"Authorization": f"Bearer {token}"}
                response = self.send(endpoint.method, url, headers=headers, **body)
                self.report.add(endpoint.name, case, check(response, {401}, endpoint=endpoint))
        headers = self.auth(_who(endpoint)) if endpoint.needs_login else {}

        for param in endpoint.path_params:
            if param in _special_values():
                continue
            bad = endpoint.url(**{**unknown, param: "not-a-uuid"})
            response = self.send(endpoint.method, bad, headers=headers, **body)
            self.report.add(
                endpoint.name, f"{param} isn't a UUID", check(response, {422}, endpoint=endpoint)
            )
        if "kind" in endpoint.path_params:
            bad = endpoint.url(**{**unknown, "kind": "passport"})
            response = self.send(endpoint.method, bad, headers=headers, **body)
            self.report.add(
                endpoint.name,
                "kind isn't a document kind",
                check(response, {422}, endpoint=endpoint),
            )
        if endpoint.path_params:
            response = self.send(endpoint.method, url, headers=headers, **body)
            expected = {403, 404} & endpoint.documented or {404}
            if endpoint.service == "payments" and "payment_method_id" in endpoint.path_params:
                expected = {404, 503}  # no Stripe locally
            self.report.add(
                endpoint.name, "unknown id", check(response, expected, endpoint=endpoint)
            )

        if endpoint.body_type == "application/json":
            bad_bodies: dict[str, dict[str, Any]] = {
                "body isn't JSON": {"content": b"{not json", "headers": _json_type(headers)},
                "body is a list": {"json": []},
                "body is a string": {"json": "hello"},
                "empty object": {"json": {}},
                "body is 2 MB": {"json": {"x": "a" * 2_000_000}},
            }
            for case, kwargs in bad_bodies.items():
                kwargs = {"headers": headers, **kwargs}
                response = self.send(endpoint.method, url, **kwargs)
                allowed = {422, 413}
                if endpoint.path_params:
                    allowed |= {403, 404}  # the unknown id may be checked first
                self.report.add(endpoint.name, case, check(response, allowed, endpoint=endpoint))
        elif endpoint.body_type == "multipart/form-data":
            response = self.send(endpoint.method, url, headers=headers, json={"a": 1})
            self.report.add(
                endpoint.name, "JSON instead of a form", check(response, {422}, endpoint=endpoint)
            )

    # -- the gateway

    def gateway(self) -> None:
        for service in SERVICES:
            internal = {
                "accounts": "/internal/users?ids=" + str(uuid.uuid4()),
                "trips": "/internal/trips",
                "routing": "/internal/routes",
                "payments": "/internal/customers/" + str(uuid.uuid4()) + "/card",
                "notifications": "/internal/anything",
            }[service]
            for label, prefix in {
                "": f"/api/{service}",
                " (double slash)": f"/api/{service}/",
                " (dot segment)": f"/api/{service}/.",
                " (percent-encoded)": f"/api/{service}",
                " (upper case)": f"/api/{service}",
            }.items():
                path = internal
                if label == " (percent-encoded)":
                    path = path.replace("/internal", "/%69nternal")
                if label == " (upper case)":
                    path = path.replace("/internal", "/INTERNAL")
                response = self.client.get(prefix + path)
                name = f"GET /api/{service}/internal/…"
                problems = []
                if response.status_code not in (400, 404, 405):
                    problems.append(f"internal route reachable: {response.status_code}")
                if LEAKS.search(response.text):
                    problems.append("internal details in the response")
                # Not "blocked at the gateway": Traefik's PathPrefix is case-sensitive and
                # doesn't decode %69, so those two reach the service, which answers 404.
                self.report.add(name, f"not reachable from outside{label}", problems)
            # The API docs are public on purpose (docs/api/README.md): they list the /internal
            # routes, which the checks above show aren't reachable (#193, finding 2).
            for page in ("/docs", "/openapi.json", "/redoc"):
                response = self.client.get(f"/api/{service}{page}")
                self.report.add(
                    f"GET /api/{service}{page}",
                    "served on purpose (docs/api/README.md)",
                    [] if response.status_code == 200 else [f"not served: {response.status_code}"],
                )


def _json_type(headers: dict[str, str]) -> dict[str, str]:
    return {**headers, "Content-Type": "application/json"}


def _special_values() -> dict[str, str]:
    return {"kind": "licence", "token": "not-a-real-share-token", "payment_method_id": "pm_nope"}


# Valid bodies for endpoints that take an ID and a body: services check the body before
# looking the ID up, so an empty body would answer 422 and hide the "unknown id" check.
VALID_BODIES: dict[str, dict[str, Any]] = {
    "POST /api/trips/{trip_id}/requests": {"lat": 49.8768, "lng": -97.1438, "pickupId": "p1"},
    "POST /api/notifications/trips/{trip_id}/messages": {"body": "hi"},
    "POST /api/accounts/admin/drivers/{user_id}/reject": {"reason": "Blurry licence."},
}


def _body_for(endpoint: Endpoint) -> dict[str, Any]:
    """A body for the token and ID cases: valid where we know one, so the 422 for a bad
    body doesn't hide what's being checked."""
    if endpoint.body_type == "application/json":
        return {"json": VALID_BODIES.get(endpoint.name, {})}
    return {}


def _who(endpoint: Endpoint) -> str:
    """Admin routes check the role before the input, so their input cases run as the admin."""
    return "admin" if endpoint.path.startswith("/admin") else "noah"


# ------------------------------------------------------------------------------- state cases

StateCase = Callable[[Sweep], None]
STATE_CASES: list[StateCase] = []


def state_case(function: StateCase) -> StateCase:
    STATE_CASES.append(function)
    return function


# The hand-written cases live in edge_case_sweep_cases.py, so this file stays the machinery.


# ------------------------------------------------------------------------------- output


def markdown(report: Report, endpoints: list[Endpoint]) -> str:
    by_endpoint: dict[str, list[Outcome]] = {}
    for outcome in report.outcomes:
        by_endpoint.setdefault(outcome.endpoint, []).append(outcome)
    lines = [
        "# Edge case sweep: per-endpoint checklist (#193)",
        "",
        "Written by `scripts/edge_case_sweep.py --markdown`; how to run it and what each case "
        "means is in [edge-case-sweep.md](edge-case-sweep.md). ✅ every case passed, ❌ a case "
        "failed (the reason follows), ⏳ the endpoint answers 501 until its issue is done.",
        "",
        "| Endpoint | Cases | Result |",
        "|---|---|---|",
    ]
    for name in sorted(by_endpoint):
        outcomes = by_endpoint[name]
        failed = [o for o in outcomes if not o.ok]
        cases = ", ".join(dict.fromkeys(o.case for o in outcomes))
        # By name, not by outcome: an endpoint whose cases are all token checks never
        # reaches its 501, but it isn't built either.
        stub = f"not built yet ({NOT_BUILT[name]})" if name in NOT_BUILT else None
        if failed:
            result = "❌ " + "; ".join(f"{o.case}: {o.detail}" for o in failed)
        elif stub:
            result = f"⏳ {stub}; its other checks pass"
        else:
            result = "✅ pass"
        lines.append(f"| `{name}` | {cases} | {result} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", default="http://localhost")
    parser.add_argument("--markdown", type=Path, help="write the checklist table here")
    args = parser.parse_args(argv)
    # An allowlist, not a blocklist: the live site has other names (its IP address), and the
    # sweep logs in past its rate limit and posts trips.
    if httpx.URL(args.site).host not in LOCAL_HOSTS:
        raise SystemExit(f"Local stack only ({', '.join(sorted(LOCAL_HOSTS))}): see the docstring.")
    password = os.environ.get("SWEEP_PASSWORD")
    if not password:
        raise SystemExit("Set SWEEP_PASSWORD to the sweep people's password.")

    import edge_case_sweep_cases  # noqa: F401  (registers STATE_CASES)

    endpoints = load_endpoints()
    with httpx.Client(base_url=args.site, timeout=30) as client:
        sweep = Sweep(client, password)
        for endpoint in endpoints:
            sweep.generic(endpoint)
        sweep.gateway()
        for case in STATE_CASES:
            case(sweep)

    report = sweep.report
    for failure in report.failures:
        print(f"FAIL  {failure.endpoint}  [{failure.case}]  {failure.detail}")
    print(
        f"\n{len(report.outcomes)} checks on {len({o.endpoint for o in report.outcomes})} "
        f"endpoints: {len(report.outcomes) - len(report.failures)} passed, "
        f"{len(report.failures)} failed, {len(report.not_built)} on endpoints not built yet"
    )
    if args.markdown:
        args.markdown.write_text(markdown(report, endpoints), "utf-8")
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
