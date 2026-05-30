from unittest.mock import AsyncMock, MagicMock

import pytest

from jvlang.agent_rpc.rpc_upload_batch import _force_foreground_page


@pytest.mark.asyncio
async def test_force_foreground_page_moves_and_focuses_page():
    page = MagicMock()
    page.evaluate = AsyncMock()
    page.bring_to_front = AsyncMock()
    page.wait_for_timeout = AsyncMock()

    await _force_foreground_page(page, "xhs upload")

    script = page.evaluate.await_args.args[0]
    assert "window.moveTo(0, 0)" in script
    assert "window.resizeTo" in script
    assert "window.focus()" in script
    page.bring_to_front.assert_awaited_once()
    page.wait_for_timeout.assert_awaited_once_with(200)


@pytest.mark.asyncio
async def test_force_foreground_page_still_brings_to_front_when_move_fails():
    page = MagicMock()
    page.evaluate = AsyncMock(side_effect=RuntimeError("blocked"))
    page.bring_to_front = AsyncMock()
    page.wait_for_timeout = AsyncMock()

    await _force_foreground_page(page, "xhs upload")

    page.bring_to_front.assert_awaited_once()
