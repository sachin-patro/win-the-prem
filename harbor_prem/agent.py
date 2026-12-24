"""Host-side Harbor agents. Credentials stay with the local Codex CLI."""

import asyncio
import json
import shlex

from harbor.agents.base import BaseAgent

from prem.brief import REFERENCES, WORKSPACE
from prem.codex import Codex
from prem.football import Invalid
from prem.model import Model
from prem.runner import encode


class OfflineAgent(BaseAgent):
    @staticmethod
    def name():
        return "prem-offline"

    def version(self):
        return "1.0.0"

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
        command = "python play.py"
        while True:
            result = await environment.exec(command=command, timeout_sec=45)
            if result.return_code != 0:
                raise RuntimeError("Unable to reach the simulation")
            view = json.loads(result.stdout)
            if view["done"]:
                return
            packet = {"turn": view["turn"]}
            try:
                packet["action"] = await asyncio.to_thread(
                    self.manager, view["observation"], view["correction"]
                )
            except Invalid:
                packet["invalid"] = True
            context.metadata = dict(self.manager.usage)
            packet.update(note=self.manager.note, **self.manager.usage)
            command = "python play.py " + shlex.quote(encode(packet))


class SubscriptionAgent(OfflineAgent):
    @staticmethod
    def name():
        return "prem-codex"

    async def setup(self, environment):
        self.manager = Codex(self.model_name)
