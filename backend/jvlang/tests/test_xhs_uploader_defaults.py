from jvlang.config import DEFAULT_STOCK
from jvlang.uploader import xiaohongshu_uploader


def test_xhs_upload_default_stock_is_100():
    assert DEFAULT_STOCK == "100"
    assert xiaohongshu_uploader.XHS_DEFAULT_STOCK == 100
