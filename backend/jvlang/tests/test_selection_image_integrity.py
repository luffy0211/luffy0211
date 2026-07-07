from jvlang.services.selection.runner import _product_has_complete_local_images


def test_product_requires_local_main_images():
    ok, reason = _product_has_complete_local_images({
        "title": "test",
        "main_images": "",
    })

    assert ok is False
    assert "主图" in reason


def test_product_rejects_incomplete_download_stats():
    ok, reason = _product_has_complete_local_images({
        "title": "test",
        "main_images": r"C:\tmp\img_01.jpg",
        "image_download": {
            "main": {"url_count": 3, "saved_count": 1, "complete": False},
            "sku": {"url_count": 0, "saved_count": 0, "complete": True},
        },
    })

    assert ok is False
    assert "不完整" in reason


def test_product_accepts_complete_local_images():
    ok, reason = _product_has_complete_local_images({
        "title": "test",
        "main_images": r"C:\tmp\img_01.jpg;C:\tmp\img_02.jpg",
        "image_download": {
            "main": {"url_count": 2, "saved_count": 2, "complete": True},
            "sku": {"url_count": 1, "saved_count": 1, "complete": True},
        },
    })

    assert ok is True
    assert reason == ""
