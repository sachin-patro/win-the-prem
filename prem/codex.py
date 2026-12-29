"""Subscription-backed manager using the official CLI, without handling credentials."""

import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .config import SHAPES, TACTICS
from .model import Model
from .positions import LINES
from .runner import ProviderFailure


def invoke(args, cwd, prompt=None):
    # Neither API keys nor endpoint/provider overrides are inherited.
    env = {
        k: os.environ[k]
        for k in ("HOME", "USER", "PATH", "LANG", "TMPDIR", "CODEX_HOME")
        if k in os.environ
    }
    try:
        return subprocess.run(
            ["codex", *args],
            cwd=cwd,
            env=env,
            input=prompt or "",
            text=True,
            capture_output=True,
            timeout=120 if prompt else 15,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProviderFailure(f"Codex CLI unavailable ({type(exc).__name__})") from exc


def schema(obs, *, action_required=False):
    """Bind the action to this turn. Codex strict output uses null for omitted keys."""

    def obj(properties):
        return dict(
            type="object",
            properties=properties,
            required=list(properties),
            additionalProperties=False,
        )

    def optional(rule):
        return dict(anyOf=[rule, dict(type="null")])

    string = dict(type="string")
    ids = dict(type="array", items=string)
    fields = {
        k: dict(type="boolean" if k == "outlet" else "string", enum=list(values))
        for k, values in TACTICS.items()
    }
    fields["formation"] = dict(type="string", enum=list(SHAPES))
    slots = obj({k: optional(string) for k in LINES})
    whole = dict(type="integer")
    if obs["phase"] == "window":
        week = dict(type="integer", enum=[obs["week"]])
        window = obs["window"]
        if window["stage"] == "enter":
            action = obj(dict(week=week, enter=dict(type="boolean")))
        else:
            buy = obj(dict(id=string, bid=whole))
            sell = obj(
                dict(
                    id=string,
                    accept=optional(dict(type="boolean", enum=[True])),
                    ask=optional(whole),
                )
            )
            action = obj(
                dict(
                    week=week,
                    round=dict(type="integer", enum=[window["round"]]),
                    buy=optional(dict(type="array", items=buy)),
                    sell=optional(dict(type="array", items=sell)),
                    done=optional(dict(type="boolean")),
                )
            )
    elif obs["phase"] == "prematch":
        fields["slots"] = optional(slots)
        targets = [p["id"] for p in obs.get("market", []) if p["fee"] <= obs["budget"]]
        fields.update(week=dict(type="integer", enum=[obs["week"]]), xi=ids, bench=ids)
        if targets:
            fields["sign"] = optional(dict(type="string", enum=targets))
        action = obj(fields)
    elif obs["phase"] != "full_time":
        stop = dict(type="string", enum=[obs["stop"]])
        hold = obj(dict(stop=stop, hold=dict(type="boolean", enum=[True])))
        changes = {key: optional(rule) for key, rule in fields.items()}
        changes.update(
            stop=stop,
            subs=optional(dict(type="array", items=ids)),
            slots=optional(slots),
        )
        action = dict(anyOf=[hold, obj(changes)])
    if action_required and obs["phase"] != "full_time":
        return obj(dict(action=action, reason=string, note=string))
    notebook = obj(
        dict(
            op=dict(
                type="string",
                enum=[
                    "report",
                    "read",
                    "search",
                    "append",
                    "write",
                    "replace",
                    "done" if obs["phase"] == "full_time" else "reflect",
                ],
            ),
            week=optional(dict(type="integer")),
            opponent=optional(string),
            find=optional(string),
            text=optional(string),
            offset=optional(dict(type="integer")),
            limit=optional(dict(type="integer")),
        )
    )
    if obs["phase"] == "full_time":
        return obj(dict(notebook=notebook))
    return obj(
        dict(
            action=optional(action),
            reason=string,
            note=string,
            notebook=optional(notebook),
        )
    )


class Codex(Model):
    reply = (
        Model.reply
        + " Use null for unused action, notebook or optional fields and an empty string for unused reason or note."
    )

    def __init__(self, model=None):
        super().__init__(model or "Codex default", client=self.complete)
        self.model = model
        self.metadata.update(
            endpoint="codex exec", auth="chatgpt", reasoning="low", protocol=3
        )

    def complete(self, body):
        with TemporaryDirectory(prefix="prem-") as cwd:
            status = invoke(["login", "status"], cwd)
            if (
                status.returncode
                or "logged in using chatgpt"
                not in (status.stdout + status.stderr).lower()
            ):
                raise ProviderFailure(
                    "Sign in with ChatGPT using codex login. API key mode is disabled."
                )
            args = [
                "exec",
                "--ignore-user-config",
                "--ephemeral",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--disable",
                "shell_tool",
                "--json",
                "-c",
                'forced_login_method="chatgpt"',
                "-c",
                'model_provider="openai"',
                "-c",
                'web_search="disabled"',
                "-c",
                'model_reasoning_effort="low"',
            ]
            output = Path(cwd) / "action.json"
            state = json.loads(body["messages"][-1]["content"])
            required = state.get("notebook_status", {}).get("action_required", False)
            output.write_text(
                json.dumps(schema(state["observation"], action_required=required))
            )
            args.extend(["--output-schema", str(output)])
            if self.model:
                args.extend(["--model", self.model])
            prompt = "\n\n".join(m["content"] for m in body["messages"])
            response = invoke([*args, "-"], cwd, prompt)
        if response.returncode:
            diagnostic = (response.stderr + response.stdout).lower()
            reason = next(
                (
                    hint
                    for hint in (
                        "usage limit",
                        "rate limit",
                        "unsupported model",
                        "not supported",
                        "not logged in",
                        "timed out",
                        "connection",
                        "unauthorized",
                        "invalid model",
                    )
                    if hint in diagnostic
                ),
                "check CLI login and model availability",
            )
            raise ProviderFailure(
                f"codex exec failed ({response.returncode}), {reason}"
            )
        message = None
        reasoning = []
        usage = {}
        completed = False
        for line in response.stdout.splitlines():
            event = json.loads(line)
            if event["type"] in ("turn.failed", "error"):
                raise ProviderFailure("Codex did not complete its turn")
            item = event.get("item", {})
            if item and item.get("type") not in ("agent_message", "reasoning"):
                raise ProviderFailure("Unexpected Codex tool activity")
            if (
                event["type"] == "item.completed"
                and item.get("type") == "agent_message"
            ):
                message = item["text"]
            if event["type"] == "item.completed" and item.get("type") == "reasoning":
                reasoning.append(item.get("text") or "")
            if event["type"] == "turn.completed":
                completed = True
                tokens = event.get("usage") or {}
                if "input_tokens" in tokens and "output_tokens" in tokens:
                    usage["total_tokens"] = (
                        tokens["input_tokens"] + tokens["output_tokens"]
                    )
        if not completed or message is None:
            raise ProviderFailure("Missing completed Codex reply")
        try:
            response = json.loads(message)
            if isinstance(response, dict):
                for key in ("action", "notebook"):
                    if response.get(key) is None:
                        response.pop(key, None)
                if isinstance(response.get("notebook"), dict):
                    response["notebook"] = {
                        k: v for k, v in response["notebook"].items() if v is not None
                    }
                message = json.dumps(response)
            if isinstance(response, dict) and isinstance(response.get("action"), dict):
                response["action"] = {
                    k: v for k, v in response["action"].items() if v is not None
                }
                if isinstance(sell := response["action"].get("sell"), list):
                    response["action"]["sell"] = [
                        {k: v for k, v in deal.items() if v is not None}
                        if isinstance(deal, dict)
                        else deal
                        for deal in sell
                    ]
                slots = response["action"].get("slots")
                if isinstance(slots, dict):
                    response["action"]["slots"] = {
                        k: v for k, v in slots.items() if v is not None
                    }
                message = json.dumps(response)
        except ValueError:
            pass  # The common adapter accounts for malformed decisions and corrections.
        return dict(
            choices=[
                dict(message=dict(content=message, reasoning="\n\n".join(reasoning)))
            ],
            usage=usage,
        )
