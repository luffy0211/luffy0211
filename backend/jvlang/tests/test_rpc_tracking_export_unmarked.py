import pytest

from jvlang.agent_rpc.rpc_tracking_export_unmarked import (
    FLAG_CONFIRM_SELECTOR,
    ORDER_SHIPMENT_CLICK_SELECTORS,
    ORDER_SHIPMENT_ROW_SELECTOR,
    RED_FLAG_RADIO_SELECTOR,
    ROW_FLAG_SELECTORS,
    TRACKING_NUMBER_SELECTORS,
    _process_tracking_page,
)


class _FakeLocator:
    def __init__(self, *, count=1, text="", on_click=None):
        self._count = count
        self._text = text
        self._on_click = on_click
        self.first = self

    async def count(self):
        return self._count

    async def wait_for(self, *args, **kwargs):
        return None

    async def scroll_into_view_if_needed(self):
        return None

    async def click(self, *args, **kwargs):
        if self._on_click:
            self._on_click()

    async def text_content(self):
        return self._text

    async def evaluate(self, _script):
        return None


class _FakeRows:
    def __init__(self, rows):
        self._rows = rows

    async def count(self):
        return len(self._rows)

    def nth(self, index):
        return self._rows[index]


class _FakeKeyboard:
    async def press(self, _key):
        return None


class _FakeRow:
    def __init__(
        self,
        page,
        status_text,
        tracking_number,
        red=False,
        red_detail=None,
        row_key="",
        stale_flag_click=False,
    ):
        self.page = page
        self.status_text = status_text
        self.tracking_number = tracking_number
        self.red = red
        self.red_detail = red_detail
        self.row_key = row_key
        self.stale_flag_click = stale_flag_click
        self._relocated = False
        self.clicked = False
        self.flag_clicked = False
        self.scrolled_to_center = False
        self.first = self

    async def count(self):
        return 1

    async def wait_for(self, *args, **kwargs):
        return None

    async def scroll_into_view_if_needed(self):
        return None

    async def evaluate(self, _script):
        if "scrollIntoView" in _script:
            self.scrolled_to_center = True
            self._relocated = True
            return None
        if "return tr && tr.getAttribute('data-row-key')" in _script:
            return self.row_key
        if self.red_detail is not None:
            return self.red_detail
        return self.red

    def locator(self, selector):
        if selector in ORDER_SHIPMENT_CLICK_SELECTORS:
            def on_click():
                self.clicked = True
                self.page.current_tracking_text = self.tracking_number

            return _FakeLocator(on_click=on_click)
        if selector in ROW_FLAG_SELECTORS:
            def on_flag_click():
                if self.stale_flag_click and not self._relocated:
                    return
                self.flag_clicked = True
                self.page.flag_modal_open = True

            return _FakeLocator(on_click=on_flag_click)
        if "aurora-modal-container" in selector:
            return _FakeLocator(count=1 if self.flag_modal_open else 0)
        return _FakeLocator(count=0)


class _FakePage:
    def __init__(self, rows):
        self.rows = rows
        self.current_tracking_text = ""
        self.flag_modal_open = False
        self.red_radio_clicked = 0
        self.confirm_clicked = 0
        self.keyboard = _FakeKeyboard()

    def locator(self, selector):
        if selector == ORDER_SHIPMENT_ROW_SELECTOR:
            return _FakeRows(self.rows)
        if "data-row-key=" in selector:
            for row in self.rows:
                if row.row_key and row.row_key in selector:
                    if "flagIcon" in selector:
                        row._relocated = True
                        return row.locator(ROW_FLAG_SELECTORS[0])
                    row._relocated = True
                    return row
            return _FakeLocator(count=0)
        if selector in TRACKING_NUMBER_SELECTORS:
            return _FakeLocator(
                count=1 if self.current_tracking_text else 0,
                text=self.current_tracking_text,
            )
        if selector == RED_FLAG_RADIO_SELECTOR:
            def on_red_click():
                self.red_radio_clicked += 1

            return _FakeLocator(
                count=1 if self.flag_modal_open else 0,
                on_click=on_red_click,
            )
        if selector == FLAG_CONFIRM_SELECTOR:
            def on_confirm_click():
                self.confirm_clicked += 1
                self.flag_modal_open = False

            return _FakeLocator(
                count=1 if self.flag_modal_open else 0,
                on_click=on_confirm_click,
            )
        if 'normalize-space()="确定"' in selector:
            return _FakeLocator()
        if "aurora-modal-container" in selector:
            return _FakeLocator(count=1 if self.flag_modal_open else 0)
        return _FakeLocator(count=0)


async def _no_sleep(_seconds):
    return None


@pytest.mark.asyncio
async def test_unmarked_tracking_export_clicks_order_shipment_for_any_status_copy():
    saved = []
    page = _FakePage([])
    rows = [
        _FakeRow(page, "1/1已签收", "SF1234567890", red=False),
        _FakeRow(page, "1/1退回中", "YT9876543210", red=False),
    ]
    page.rows = rows

    seen = set()
    new_numbers = []
    count = await _process_tracking_page(page, seen, new_numbers, saved.append, sleep=_no_sleep)

    assert count == 2
    assert new_numbers == ["SF1234567890", "YT9876543210"]
    assert saved == new_numbers
    assert [row.clicked for row in rows] == [True, True]
    assert [row.flag_clicked for row in rows] == [True, True]
    assert page.red_radio_clicked == 2
    assert page.confirm_clicked == 2


@pytest.mark.asyncio
async def test_unmarked_tracking_export_skips_manual_red_tag_before_clicking_logistics():
    saved = []
    page = _FakePage([])
    rows = [
        _FakeRow(page, "1/1已签收", "SF0000000001", red=True),
        _FakeRow(page, "1/1已签收", "SF0000000002", red=False),
    ]
    page.rows = rows

    seen = set()
    new_numbers = []
    count = await _process_tracking_page(page, seen, new_numbers, saved.append, sleep=_no_sleep)

    assert count == 1
    assert new_numbers == ["SF0000000002"]
    assert saved == new_numbers
    assert [row.clicked for row in rows] == [False, True]
    assert [row.flag_clicked for row in rows] == [False, True]
    assert page.red_radio_clicked == 1
    assert page.confirm_clicked == 1


@pytest.mark.asyncio
async def test_unmarked_tracking_export_skips_red_tag_detail_before_clicking_logistics():
    saved = []
    page = _FakePage([])
    rows = [
        _FakeRow(
            page,
            "1/1已签收",
            "SF0000000001",
            red_detail={
                "hasRed": True,
                "rowKey": "child_1",
                "parentKey": "parent_1",
                "flags": [{"owner": "related", "reason": "red_style", "className": "flagIcon"}],
                "redFlags": [{"owner": "related", "reason": "red_style", "className": "flagIcon"}],
            },
        ),
        _FakeRow(
            page,
            "1/1已签收",
            "SF0000000002",
            red_detail={"hasRed": False, "rowKey": "child_2", "flags": [], "redFlags": []},
        ),
    ]
    page.rows = rows

    seen = set()
    new_numbers = []
    count = await _process_tracking_page(page, seen, new_numbers, saved.append, sleep=_no_sleep)

    assert count == 1
    assert new_numbers == ["SF0000000002"]
    assert saved == new_numbers
    assert [row.clicked for row in rows] == [False, True]
    assert [row.flag_clicked for row in rows] == [False, True]
    assert page.red_radio_clicked == 1
    assert page.confirm_clicked == 1


@pytest.mark.asyncio
async def test_unmarked_tracking_export_exports_already_seen_numbers_without_red_tag():
    saved = []
    page = _FakePage([])
    rows = [_FakeRow(page, "1/1退回中", "SF1234567890", red=False)]
    page.rows = rows

    seen = {"SF1234567890"}
    new_numbers = []
    count = await _process_tracking_page(page, seen, new_numbers, saved.append, sleep=_no_sleep)

    assert count == 1
    assert new_numbers == ["SF1234567890"]
    assert saved == new_numbers
    assert rows[0].clicked is True
    assert rows[0].flag_clicked is True
    assert page.red_radio_clicked == 1
    assert page.confirm_clicked == 1


@pytest.mark.asyncio
async def test_unmarked_tracking_export_relocates_row_before_marking_red():
    saved = []
    page = _FakePage([])
    row = _FakeRow(
        page,
        "1/1閫€鍥炰腑",
        "SF2222222222",
        red_detail={"hasRed": False, "rowKey": "child_42", "flags": [], "redFlags": []},
        row_key="child_42",
        stale_flag_click=True,
    )
    page.rows = [row]

    seen = set()
    new_numbers = []
    count = await _process_tracking_page(page, seen, new_numbers, saved.append, sleep=_no_sleep)

    assert count == 1
    assert new_numbers == ["SF2222222222"]
    assert saved == new_numbers
    assert row.clicked is True
    assert row.scrolled_to_center is True
    assert row.flag_clicked is True
    assert page.red_radio_clicked == 1
    assert page.confirm_clicked == 1
