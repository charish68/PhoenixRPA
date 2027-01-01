"""What happens around a heal: failures, and when the result is saved."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from phoenixrpa.healing.models import HealingResult
from phoenixrpa.workflow.dispatcher import WorkflowDispatcher


def make_dispatcher(healing_result):
    healer = MagicMock()
    healer.find_best_selector = AsyncMock(return_value=healing_result)
    dispatcher = WorkflowDispatcher(
        SimpleNamespace(healer=healer), MagicMock(), MagicMock()
    )
    dispatcher.workflow_service = MagicMock()
    return dispatcher


def make_step():
    return SimpleNamespace(selector="#old", job_id=1, step_order=1)


@pytest.mark.asyncio
@pytest.mark.parametrize("healing_result", [
    None,
    "#old",
    HealingResult(status="FAILED", original_selector="#old"),
])
async def test_original_error_is_kept_when_not_healed(healing_result):
    dispatcher = make_dispatcher(healing_result)
    action = AsyncMock(side_effect=TimeoutError("button is disabled"))

    with pytest.raises(TimeoutError, match="button is disabled"):
        await dispatcher._execute_with_healing(make_step(), action)


@pytest.mark.asyncio
@pytest.mark.parametrize("works", [True, False])
async def test_selector_is_saved_only_after_it_works(works):
    dispatcher = make_dispatcher(
        HealingResult(
            status="HEALED",
            original_selector="#old",
            healed_selector="#new",
        )
    )
    second = None if works else TimeoutError("still broken")
    action = AsyncMock(side_effect=[TimeoutError("gone"), second])

    if works:
        await dispatcher._execute_with_healing(make_step(), action)
    else:
        with pytest.raises(TimeoutError, match="still broken"):
            await dispatcher._execute_with_healing(make_step(), action)

    saved = dispatcher.workflow_service.update_selector.called
    assert saved is works
