"""Advisor Engine — Thin LLM layer over deterministic results.

Supports two backends:
  1. API   — OpenAI-compatible endpoint (MegaLLM, default)
  2. Local — HuggingFace transformers pipeline (openai/gpt-oss-20b)

Responsibilities:
  - Accept structured result dicts (from schema.py)
  - Build prompts (from prompt_builder.py)
  - Call LLM via chosen backend
  - Return markdown string

Does NOT:
  - Run analysis engines
  - Modify scores
  - Store any data
"""

from __future__ import annotations

import os
from typing import Any, Optional


class AdvisorEngine:
    """AI remediation intelligence layer.

    Backends:
      - ``api``   : calls MegaLLM (or any OpenAI-compat endpoint)
      - ``local`` : runs openai/gpt-oss-20b via transformers pipeline
    """

    DEFAULT_API_MODEL = "openai-gpt-oss-20b"
    DEFAULT_LOCAL_MODEL = "openai/gpt-oss-20b"
    DEFAULT_BASE_URL = "https://ai.megallm.io/v1"

    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        local: bool = False,
    ):
        self._local = local
        self._api_key = api_key
        self._pipe = None  # lazy-loaded transformers pipeline

        if local:
            self.model = model or self.DEFAULT_LOCAL_MODEL
        else:
            self.model = model or self.DEFAULT_API_MODEL

    # ── public API ──────────────────────────────────────────────────

    def advise(self, results_json: dict[str, Any]) -> str:
        """Generate advisory markdown from analysis results."""

        from devguard.engines.advisor.prompt_builder import (
            SYSTEM_PROMPT,
            build_advise_prompt,
        )

        user_prompt = build_advise_prompt(results_json)
        return self._generate(SYSTEM_PROMPT, user_prompt)

    def advise_simulation(
        self,
        results_json: dict[str, Any],
        simulation_json: dict[str, Any],
    ) -> str:
        """Generate advisory markdown for a simulation scenario."""

        from devguard.engines.advisor.prompt_builder import (
            SYSTEM_PROMPT,
            build_simulate_prompt,
        )

        user_prompt = build_simulate_prompt(results_json, simulation_json)
        return self._generate(SYSTEM_PROMPT, user_prompt)

    # ── dispatch ────────────────────────────────────────────────────

    def _generate(self, system_prompt: str, user_prompt: str) -> str:
        if self._local:
            return self._call_local(system_prompt, user_prompt)
        return self._call_api(system_prompt, user_prompt)

    # ── Backend 1: API ──────────────────────────────────────────────

    def _resolve_api_key(self) -> str:
        key = self._api_key or os.getenv("MEGALLM_API_KEY")
        if not key:
            raise RuntimeError(
                "Provide --api-key or set the MEGALLM_API_KEY env var.\n"
                "  export MEGALLM_API_KEY=sk-..."
            )
        return key

    def _call_api(self, system_prompt: str, user_prompt: str) -> str:
        """Call the OpenAI-compatible API."""

        api_key = self._resolve_api_key()
        base_url = os.getenv("DEVGUARD_API_BASE", self.DEFAULT_BASE_URL)

        try:
            from openai import OpenAI
        except ImportError:
            raise RuntimeError(
                "The `openai` package is required for API mode.\n"
                "  pip install openai>=1.0.0"
            )

        client = OpenAI(api_key=api_key, base_url=base_url)

        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.4,
            max_tokens=2048,
        )

        return response.choices[0].message.content or ""

    # ── Backend 2: Local transformers ───────────────────────────────

    def _call_local(self, system_prompt: str, user_prompt: str) -> str:
        """Run inference via HuggingFace transformers pipeline."""

        try:
            from transformers import pipeline as hf_pipeline
        except ImportError:
            raise RuntimeError(
                "Local mode requires transformers.\n"
                "  pip install -U transformers kernels torch"
            )

        if self._pipe is None:
            self._pipe = hf_pipeline(
                "text-generation",
                model=self.model,
                dtype="auto",
                device_map="auto",
            )

        messages = [
            {"role": "system", "content": "Reasoning: high\n\n" + system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        outputs = self._pipe(messages, max_new_tokens=2048)
        return outputs[0]["generated_text"][-1].get("content", "")
