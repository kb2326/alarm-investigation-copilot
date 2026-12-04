"""Fault injection for tests and the degraded demo (SIM_FAULTS=name:action,...)."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from fastapi import Request

from .errors import CODE_FOR_STATUS, ApiError

ACTIONS = ("429", "500", "502", "503", "slow")


@dataclass(frozen=True)
class FaultPlan:
    actions: dict[str, str] = field(default_factory=dict)

    @classmethod
    def parse(cls, spec: str) -> "FaultPlan":
        actions: dict[str, str] = {}
        for part in spec.split(","):
            part = part.strip()
            if not part:
                continue
            name, _, action = part.partition(":")
            if action not in ACTIONS:
                raise ValueError(f"Unknown fault action {action!r} for {name!r}; use {ACTIONS}")
            actions[name.strip()] = action
        return cls(actions)

    def action_for(self, name: str) -> str | None:
        return self.actions.get(name)


def fault(name: str) -> Callable[[Request], Awaitable[None]]:
    """Dependency that applies the configured fault for this route, if any."""

    async def apply(request: Request) -> None:
        plan: FaultPlan = request.app.state.faults
        action = plan.action_for(name)
        if action is None:
            return
        if action == "slow":
            await asyncio.sleep(request.app.state.settings.slow_seconds)
            return
        status = int(action)
        # Like real rate limiters, a 429 says when to come back.
        headers = {"Retry-After": "1"} if status == 429 else None
        raise ApiError(
            status, CODE_FOR_STATUS[status], f"Injected fault for {name!r}", None, headers
        )

    return apply
