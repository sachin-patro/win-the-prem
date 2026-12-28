"""Host-side Harbor agents. Keep model credentials out of the task."""

import asyncio
import json
import os
import shlex

from harbor.agents.base import BaseAgent

from prem.brief import REFERENCES, WORKSPACE
from prem.codex import Codex
from prem.decisions import InvalidReply
from prem.football import Invalid
from prem.model import Model
from prem.notebook import Request
from prem.openrouter import Budget, OpenRouter
from prem.runner import encode
from prem.trace import TRACE, write


class OfflineAgent(BaseAgent):
    @staticmethod
    def name():
        return "prem-offline"

    def version(self):
        return "2.0.0"

    async def setup(self, environment):
        self.manager = Model()

    async def run(self, instruction, environment, context):
        # Read the exported task's materials, even if the host checkout changed.
        docs = await environment.exec(
            command=shlex.join(["cat", *REFERENCES]), timeout_sec=15
        )
        if docs.return_code:
            raise RuntimeError("Missing manager reference documents")
        self.manager.set_task(instruction.partition(WORKSPACE)[0], docs.stdout)
        turn = None

        def trace(obs, **reply):
            # Reasoning stays with the host's logs. The task never receives it.
            write(
                self.logs_dir / TRACE,
                event="reply",
                turn=turn,
                week=obs.get("week"),
                phase=obs["phase"],
                stop=obs.get("stop"),
                **reply,
            )

        self.manager.trace = trace
        command = "python play.py"
        while True:
            result = await environment.exec(command=command, timeout_sec=45)
            if result.return_code != 0:
                raise RuntimeError("Unable to reach the simulation")
            view = json.loads(result.stdout)
            if view["done"]:
                return
            self.manager.notebook_text = view["notebook_text"]
            self.manager.notebook_status = view.get("notebook_status")
            self.manager.notebook_results = view.get("notebook_results", [])
            turn = view["turn"]
            packet = {"turn": turn}
            try:
                answer = await asyncio.to_thread(
                    self.manager, view["observation"], view["correction"]
                )
                if isinstance(answer, Request):
                    packet["notebook"] = answer.operation
                else:
                    packet["action"] = answer
            except Invalid as exc:
                packet.update(invalid=True, error=str(exc))
                if isinstance(exc, InvalidReply):
                    packet["response"] = exc.response
            context.metadata = dict(self.manager.usage)
            packet.update(
                reason=self.manager.reason,
                note=self.manager.note,
                **self.manager.usage,
            )
            command = "python play.py " + shlex.quote(encode(packet))


class SubscriptionAgent(OfflineAgent):
    @staticmethod
    def name():
        return "prem-codex"

    async def setup(self, environment):
        self.manager = Codex(self.model_name)


class OpenRouterAgent(OfflineAgent):
    @staticmethod
    def name():
        return "prem-openrouter"

    async def setup(self, environment):
        config = json.loads(os.environ["PREM_OPENROUTER_CONFIG"])
        model = config.pop("model")
        self.manager = OpenRouter(model, Budget(**config), "harbor")

    async def run(self, instruction, environment, context):
        try:
            await super().run(instruction, environment, context)
        finally:
            self.manager.budget.export()
            usage = self.manager.usage
            context.metadata = dict(usage, model=self.manager.metadata["model"])
            context.n_input_tokens = usage["prompt_tokens"]
            context.n_output_tokens = usage["completion_tokens"]
            context.cost_usd = usage["cost"]
