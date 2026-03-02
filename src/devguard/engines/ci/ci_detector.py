"""CI provider detector — identifies CI environment from ENV variables.

Inspired by Danger's CI source detection pattern:
  - Each provider has a key ENV variable to detect
  - Provider determines suggested output format
  - Extracts PR/branch/commit context when available

This module has ZERO side effects and is independently testable.
"""

import os
from typing import Optional

from devguard.engines.ci.models import CIContext


class CIDetector:
    """Detect CI provider and extract build context from environment.

    Danger-inspired pattern: each CI provider sets unique ENV variables.
    We inspect those to determine which provider is running.

    Usage:
        ctx = CIDetector.detect()
        print(ctx.provider)           # "github_actions"
        print(ctx.suggested_format)   # "github"
        print(ctx.is_pr)              # True
    """

    # Provider definitions: ENV key → (provider_name, output_format)
    PROVIDERS = [
        {
            "name": "github_actions",
            "env_key": "GITHUB_ACTIONS",
            "format": "github",
            "repo_env": "GITHUB_REPOSITORY",
            "branch_env": "GITHUB_REF_NAME",
            "sha_env": "GITHUB_SHA",
            "pr_env": "GITHUB_EVENT_NAME",
            "pr_values": ["pull_request", "pull_request_target"],
        },
        {
            "name": "gitlab_ci",
            "env_key": "GITLAB_CI",
            "format": "gitlab",
            "repo_env": "CI_PROJECT_PATH",
            "branch_env": "CI_COMMIT_REF_NAME",
            "sha_env": "CI_COMMIT_SHA",
            "pr_env": "CI_MERGE_REQUEST_IID",
        },
        {
            "name": "jenkins",
            "env_key": "JENKINS_URL",
            "format": "terminal",
            "repo_env": None,
            "branch_env": "GIT_BRANCH",
            "sha_env": "GIT_COMMIT",
            "pr_env": "CHANGE_ID",
        },
        {
            "name": "circleci",
            "env_key": "CIRCLECI",
            "format": "terminal",
            "repo_env": "CIRCLE_PROJECT_REPONAME",
            "branch_env": "CIRCLE_BRANCH",
            "sha_env": "CIRCLE_SHA1",
            "pr_env": "CIRCLE_PULL_REQUEST",
        },
        {
            "name": "travis_ci",
            "env_key": "TRAVIS",
            "format": "terminal",
            "repo_env": "TRAVIS_REPO_SLUG",
            "branch_env": "TRAVIS_BRANCH",
            "sha_env": "TRAVIS_COMMIT",
            "pr_env": "TRAVIS_PULL_REQUEST",
            "pr_false_value": "false",
        },
        {
            "name": "azure_pipelines",
            "env_key": "TF_BUILD",
            "format": "terminal",
            "repo_env": "BUILD_REPOSITORY_NAME",
            "branch_env": "BUILD_SOURCEBRANCH",
            "sha_env": "BUILD_SOURCEVERSION",
            "pr_env": "SYSTEM_PULLREQUEST_PULLREQUESTID",
        },
        {
            "name": "bitbucket_pipelines",
            "env_key": "BITBUCKET_PIPELINE_UUID",
            "format": "terminal",
            "repo_env": "BITBUCKET_REPO_FULL_NAME",
            "branch_env": "BITBUCKET_BRANCH",
            "sha_env": "BITBUCKET_COMMIT",
            "pr_env": "BITBUCKET_PR_ID",
        },
    ]

    @classmethod
    def detect(cls, env: Optional[dict] = None) -> CIContext:
        """Detect CI provider from environment variables.

        Args:
            env: Environment dict. Defaults to os.environ.

        Returns:
            CIContext with provider info and build context.
        """
        if env is None:
            env = dict(os.environ)

        # Check generic CI indicator first
        is_ci = env.get("CI", "").lower() in ("true", "1", "yes")

        for provider_def in cls.PROVIDERS:
            if env.get(provider_def["env_key"]):
                return cls._build_context(provider_def, env, is_ci=True)

        # Fallback: check generic CI env
        if is_ci:
            return CIContext(
                provider="unknown_ci",
                is_ci=True,
                suggested_format="terminal",
            )

        # Local execution
        return CIContext(
            provider="local",
            is_ci=False,
            suggested_format="terminal",
        )

    @classmethod
    def _build_context(cls, provider_def: dict, env: dict, is_ci: bool) -> CIContext:
        """Build CIContext from a matched provider definition."""
        # Determine if this is a PR
        is_pr = False
        pr_number = None
        pr_env = provider_def.get("pr_env")

        if pr_env:
            pr_value = env.get(pr_env, "")
            pr_false = provider_def.get("pr_false_value", "")

            if isinstance(provider_def.get("pr_values"), list):
                # GitHub Actions style: check event name against list
                is_pr = pr_value in provider_def["pr_values"]
            elif pr_value and pr_value != pr_false:
                is_pr = True
                # Try to extract PR number
                try:
                    pr_number = int(pr_value)
                except (ValueError, TypeError):
                    # PR value might be a URL (CircleCI) or non-numeric
                    pass

        return CIContext(
            provider=provider_def["name"],
            is_ci=is_ci,
            is_pr=is_pr,
            suggested_format=provider_def["format"],
            repo_slug=env.get(provider_def.get("repo_env", "")) if provider_def.get("repo_env") else None,
            pr_number=pr_number,
            branch=env.get(provider_def.get("branch_env", "")),
            commit_sha=env.get(provider_def.get("sha_env", "")),
        )
