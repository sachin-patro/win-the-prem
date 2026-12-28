"""Explicit opt-in OpenRouter adapter with durable, shared USD reservations."""

import json
import os
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .decisions import InvalidReply
from .football import Invalid, require
from .model import TIMEOUT, Model
from .notebook import Request as NotebookRequest
from .runner import ProviderFailure, encode, save

BASE = "https://openrouter.ai/api/v1"
UNIT = 10**9  # integer billionths of a dollar, rounded up per charge
TYPICAL_REPLY = 800  # output tokens set aside per call, not a cap


def money(value, *, zero=False):
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise Invalid("Expected a USD amount") from None
    require(
        amount.is_finite() and 0 <= amount <= 1_000_000 and (zero or amount > 0),
        "Expected a finite positive USD amount (at most 1,000,000)",
    )
    return amount


def validate_model(name):
    require(
        isinstance(name, str)
        and re.fullmatch(r"[\w.-]+/[\w.-]+(:[\w.-]+)?", name, re.ASCII)
        and not name.lower().endswith(":online"),
        "Set --model to a text model ID such as provider/model",
    )


def api_key():
    key = os.environ.get("OPENROUTER_API_KEY", "")
    require(
        key
        and key.isascii()
        and key.isprintable()
        and not any(c.isspace() for c in key),
        "Set OPENROUTER_API_KEY in the environment",
    )
    return key


def add_options(parser):
    parser.add_argument(
        "--max-cost-usd", help="OpenRouter spending limit for this experiment in USD"
    )
    parser.add_argument(
        "--input-price-limit", help="Maximum USD per million input tokens (default 1)"
    )
    parser.add_argument(
        "--output-price-limit", help="Maximum USD per million output tokens (default 4)"
    )


def options(args, enabled, models):
    values = (args.max_cost_usd, args.input_price_limit, args.output_price_limit)
    if not enabled:
        require(
            not any(v is not None for v in values),
            "Price and spend limits require OpenRouter",
        )
        return None
    for model in models:
        validate_model(model)
    require(len(set(models)) == len(models), "Provide distinct model IDs")
    require(args.max_cost_usd is not None, "OpenRouter requires --max-cost-usd")
    limits = {
        "max_cost_usd": str(money(args.max_cost_usd)),
        "input_rate": str(
            money(
                args.input_price_limit if args.input_price_limit is not None else 1,
                zero=True,
            )
        ),
        "output_rate": str(
            money(
                args.output_price_limit if args.output_price_limit is not None else 4,
                zero=True,
            )
        ),
    }
    api_key()
    return limits


def units(amount):
    return int((amount * UNIT).to_integral_value(rounding=ROUND_CEILING))


class Budget:
    """One ledger per experiment root. Serialize reservations, never network I/O."""

    def __init__(
        self, root, max_cost_usd, input_rate=1, output_rate=4, *, resume=False
    ):
        cap = money(max_cost_usd)
        self.limit = int(cap * UNIT)
        require(self.limit > 0, "Budget is below accounting precision")
        self.input_rate = money(input_rate, zero=True)
        self.output_rate = money(output_rate, zero=True)
        self.path = Path(root) / "openrouter.sqlite3"
        require(
            not resume or self.path.is_file(),
            "Cannot resume without the original OpenRouter ledger",
        )
        self.path.parent.mkdir(exist_ok=True, parents=True)
        with self.transaction() as db:
            if resume:
                require(
                    db.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='calls'"
                    ).fetchone(),
                    "Missing OpenRouter call history",
                )
            db.execute("""CREATE TABLE IF NOT EXISTS calls (
                id INTEGER PRIMARY KEY, run TEXT, model TEXT, week INTEGER, phase TEXT,
                stop TEXT, correction INTEGER, reserved INTEGER, cost INTEGER,
                prompt_tokens INTEGER, completion_tokens INTEGER, tokens INTEGER,
                elapsed_ms INTEGER, status TEXT DEFAULT 'pending')""")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=15)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            yield db

    def estimate(self, body):
        # Replies are uncapped, so allow for a typical one and record the real cost.
        # The prompt side is conservative across tokenizers and chat wrappers.
        prompt = len(encode(body["messages"]).encode()) + 1024
        return units(
            (self.input_rate * prompt + self.output_rate * TYPICAL_REPLY) / 1_000_000
        )

    def reserve(self, run, body, obs, correction, *, last_turn=None):
        estimate = self.estimate(body)
        with self.transaction() as db:
            spent = db.execute(
                "SELECT coalesce(sum(coalesce(cost,reserved)),0) FROM calls"
            ).fetchone()[0]
            # Never invite a tool call when only one more decision prompt fits.
            # Do this under the same lock as the actual reservation.
            action_only = last_turn is not None and spent + 2 * estimate > self.limit
            if action_only:
                body["messages"] = last_turn(self.limit - spent)
                estimate = self.estimate(body)
            if spent + estimate > self.limit:
                raise ProviderFailure(
                    f"OpenRouter budget stop. ${spent / UNIT:.9f} spent or reserved, "
                    f"${estimate / UNIT:.9f} needed for the next call, limit ${self.limit / UNIT:g}"
                )
            cursor = db.execute(
                """INSERT INTO calls
                (run,model,week,phase,stop,correction,reserved) VALUES (?,?,?,?,?,?,?)""",
                (
                    run,
                    body["model"],
                    obs.get("week"),
                    obs["phase"],
                    obs.get("stop"),
                    correction,
                    estimate,
                ),
            )
            return cursor.lastrowid, estimate, action_only

    def settle(self, number, elapsed, status, cost, tokens):
        with self.transaction() as db:
            db.execute(
                """UPDATE calls SET elapsed_ms=?,status=?,cost=?,
                prompt_tokens=?,completion_tokens=?,tokens=? WHERE id=?""",
                (elapsed, status, cost, *tokens, number),
            )

    STATS = """count(*) AS calls, sum(correction) AS corrections,
                sum(prompt_tokens) AS prompt_tokens, sum(completion_tokens) AS completion_tokens,
                sum(tokens) AS tokens, sum(elapsed_ms) AS latency_ms,
                sum(cost) AS cost, sum(CASE WHEN cost IS NULL THEN reserved ELSE 0 END) AS reserved,
                count(*) - count(cost) AS unconfirmed_calls FROM calls"""

    @staticmethod
    def stats(row):
        result = {k: v if v is not None else 0 for k, v in dict(row).items()}
        result["cost"] /= UNIT
        result["reserved"] /= UNIT
        return result

    def usage(self, run):
        with self.transaction() as db:
            return self.stats(
                db.execute("SELECT " + self.STATS + " WHERE run=?", (run,)).fetchone()
            )

    def export(self):
        with self.transaction() as db:
            calls = [dict(row) for row in db.execute("SELECT * FROM calls ORDER BY id")]
            totals = self.stats(db.execute("SELECT " + self.STATS).fetchone())
            matches = [
                self.stats(row)
                for row in db.execute(
                    "SELECT model,run,week,"
                    + self.STATS
                    + " WHERE week IS NOT NULL GROUP BY model,run,week ORDER BY min(id)"
                )
            ]
            models = [
                self.stats(row)
                for row in db.execute(
                    "SELECT model," + self.STATS + " GROUP BY model ORDER BY min(id)"
                )
            ]
            for item in calls:
                for key in ("reserved", "cost"):
                    if item[key] is not None:
                        item[key] /= UNIT
            save(
                self.path.with_name("openrouter-usage.json"),
                dict(
                    limit_usd=self.limit / UNIT,
                    totals=totals,
                    models=models,
                    matches=matches,
                    attempts=calls,
                ),
            )


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def post(body):
    req = Request(
        BASE + "/chat/completions",
        data=encode(body).encode(),
        headers={
            "Authorization": "Bearer " + api_key(),
            "Content-Type": "application/json",
        },
    )
    with build_opener(NoRedirect()).open(req, timeout=TIMEOUT) as response:
        return json.load(response, parse_float=Decimal)


class OpenRouter(Model):
    def __init__(self, model, budget, run_id=None):
        validate_model(model)
        require(isinstance(budget, Budget), "OpenRouter requires --max-cost-usd")
        api_key()
        super().__init__(model, endpoint=BASE)
        self.budget = budget
        self.metadata.update(
            provider="openrouter",
            protocol=2,
            max_price={
                "prompt": float(budget.input_rate),
                "completion": float(budget.output_rate),
                "request": 0,
            },
        )
        self.bind_run(run_id or model)

    def bind_run(self, run_id):
        self.run_id = run_id
        self.usage = self.budget.usage(run_id)
        self.week = None

    def restore(self, rows, result):
        # A crash can leave paid attempts beyond the last committed decision.
        if rows:
            self.note = rows[-1]["note"]
            self.week = rows[-1]["week"]

    def __call__(self, obs, error):
        body = self.payload(obs, error)
        body.update(
            response_format={"type": "json_object"},
            provider={
                "require_parameters": True,
                "allow_fallbacks": False,
                "max_price": self.metadata["max_price"],
            },
        )
        if "week" in obs:
            self.week = obs["week"]

        def last_turn(available):
            state = json.loads(body["messages"][-1]["content"])
            state["notebook_status"] = dict(
                remaining=0, action_required=True, reason="Low budget"
            )
            messages = [body["messages"][0], dict(role="user", content=encode(state))]
            if self.budget.estimate(dict(body, messages=messages)) > available:
                state.pop("notebook_results", None)
                messages[-1]["content"] = encode(state)
            return messages

        number, estimate, action_only = self.budget.reserve(
            self.run_id,
            body,
            dict(obs, week=self.week),
            error is not None,
            last_turn=last_turn
            if self.notebook_status and obs["phase"] != "full_time"
            else None,
        )
        start = time.monotonic()
        cost = None
        tokens = [None] * 3
        status = "unconfirmed"
        try:
            data = post(body)
            usage = data.get("usage") or {}
            if usage.get("cost") is None:
                raise ProviderFailure(
                    "OpenRouter did not report cost. Reservation retained"
                )
            try:
                cost = units(money(usage["cost"], zero=True))
            except Invalid:
                raise ProviderFailure(
                    "Invalid OpenRouter cost. Reservation retained"
                ) from None
            status = "error"
            tokens = [
                usage.get(k)
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            ]
            if not all(type(n) is int and 0 <= n < 2**40 for n in tokens):
                tokens = [None] * 3
                raise ProviderFailure("Missing or invalid OpenRouter token counts")
            # A long reply may cost more than its reservation, but never more than
            # the price ceilings allow for the tokens it reports.
            extra = max(0, tokens[1] - TYPICAL_REPLY)
            if cost > estimate + units(self.budget.output_rate * extra / 1_000_000):
                raise ProviderFailure(
                    "OpenRouter charge exceeded the price limits. Review pricing before resuming"
                )
            choice = data["choices"][0]
            if (
                data.get("error")
                or choice.get("error")
                or choice.get("finish_reason") in ("error", "content_filter")
            ):
                raise ProviderFailure("OpenRouter generation failed")
            raw = choice["message"]["content"]
            status = "received"
        except HTTPError as exc:
            status = f"http_{exc.code}"
            exc.close()
            raise ProviderFailure(
                f"OpenRouter HTTP {exc.code}. No automatic retries"
            ) from None
        except (
            OSError,
            HTTPException,
            ValueError,
            TypeError,
            IndexError,
            KeyError,
            AttributeError,
        ) as exc:
            raise ProviderFailure(
                f"OpenRouter request failed ({type(exc).__name__})"
            ) from None
        finally:
            elapsed = round(1000 * (time.monotonic() - start))
            self.budget.settle(number, elapsed, status, cost, tokens)
            self.usage = self.budget.usage(self.run_id)
        self.keep(obs, data)
        answer = self.parse(raw)
        if action_only and isinstance(answer, NotebookRequest):
            raise InvalidReply("Low budget. Submit the football action now.", raw)
        return answer
