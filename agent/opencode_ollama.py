import json
from pathlib import Path

import requests

from harbor.agents.installed.base import (
    BaseInstalledAgent,
    with_prompt_template,
)
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext


class OllamaAgent(BaseInstalledAgent):

    RESPONSE_FILE = "/tmp/ollama-response.json"

    @staticmethod
    def name() -> str:
        return "ollama"

    async def install(
        self,
        environment: BaseEnvironment,
    ) -> None:

        # Install script (or leave empty if Ollama is already in the image)
        await self.exec_as_agent(
            environment,
            command="""
set -euxo pipefail

""",
        )

    @with_prompt_template
    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:

        payload = {
            "model": "qwen2.5-coder:7b",
            "prompt": instruction,
            "stream": False,
        }

        response = requests.post(
            "http://127.0.0.1:11434/api/generate",
            json=payload,
            timeout=600,
        )

        response.raise_for_status()

        data = response.json()

        Path(self.RESPONSE_FILE).write_text(
            json.dumps(data, indent=2),
            encoding="utf-8",
        )

        print(data["response"])

    def populate_context_post_run(
        self,
        context: AgentContext,
    ):
        from pathlib import Path
        import json

        response_file = Path("/tmp/ollama-response.json")

        if not response_file.exists():
            return

        data = json.loads(response_file.read_text())

        if context.metadata is None:
            context.metadata = {}

        context.metadata["response"] = data.get("response")

        context.n_input_tokens = data.get("prompt_eval_count", 0)
        context.n_output_tokens = data.get("eval_count", 0)
        context.cost_usd = 0.0