from unittest.mock import AsyncMock

import pytest

from jvlang.uploader import pinduoduo_uploader as pdd


def test_extract_pdd_goods_id_from_url_supports_known_id_params():
    assert pdd.extract_pdd_goods_id_from_url(
        "https://mms.pinduoduo.com/goods/goods_add/index?id=193&goods_id=962165676543"
    ) == "962165676543"
    assert pdd.extract_pdd_goods_id_from_url(
        "https://mms.pinduoduo.com/goods/goods_add/index?product_id=962165676544&id=193"
    ) == "962165676544"
    assert pdd.extract_pdd_goods_id_from_url(
        "https://mms.pinduoduo.com/goods/goods_add/index?spu_id=spu_962165676545&id=193"
    ) == "spu_962165676545"


def test_extract_pdd_goods_id_from_url_ignores_generic_id():
    assert pdd.extract_pdd_goods_id_from_url(
        "https://mms.pinduoduo.com/goods/goods_add/index?type=add&id=193172284427"
    ) == ""


def test_remaining_pdd_upload_files_respects_img_06_last():
    files = [r"C:\tmp\img_01.jpg", r"C:\tmp\img_06.jpg", r"C:\tmp\img_02.jpg"]

    assert pdd._remaining_pdd_upload_files(files, 1) == [r"C:\tmp\img_02.jpg", r"C:\tmp\img_06.jpg"]
    assert pdd._remaining_pdd_upload_files(files, 2) == [r"C:\tmp\img_06.jpg"]
    assert pdd._remaining_pdd_upload_files(files, 3) == []


@pytest.mark.asyncio
async def test_fill_pdd_important_attributes_allows_no_detected_states(monkeypatch):
    monkeypatch.setattr(pdd, "_get_pdd_important_attr_states", AsyncMock(return_value=[]))

    assert await pdd.fill_pdd_important_attributes_fallback(AsyncMock(), {}) is True


@pytest.mark.asyncio
async def test_fill_pdd_important_attributes_blocks_remaining_empty(monkeypatch):
    empty_state = {"attrName": "袖长", "empty": True}
    get_states = AsyncMock(side_effect=[[empty_state], [empty_state]])
    fill_attr = AsyncMock(return_value=False)
    monkeypatch.setattr(pdd, "_get_pdd_important_attr_states", get_states)
    monkeypatch.setattr(pdd, "_fill_pdd_attribute_candidates", fill_attr)

    assert await pdd.fill_pdd_important_attributes_fallback(AsyncMock(), {"attrs": {}}) is False
    fill_attr.assert_awaited_once()


@pytest.mark.asyncio
async def test_fill_pdd_important_attributes_passes_after_filling(monkeypatch):
    empty_state = {"attrName": "袖长", "empty": True}
    get_states = AsyncMock(side_effect=[[empty_state], []])
    monkeypatch.setattr(pdd, "_get_pdd_important_attr_states", get_states)
    monkeypatch.setattr(pdd, "_fill_pdd_attribute_candidates", AsyncMock(return_value=True))

    assert await pdd.fill_pdd_important_attributes_fallback(AsyncMock(), {"attrs": {"袖长": "短袖"}}) is True
