import pytest
from unittest.mock import patch, MagicMock

from jvlang.utils.image import (
    get_images_from_folder,
    sanitize_filename,
    fix_image_url,
    IMAGE_EXTENSIONS,
)


# ── get_images_from_folder ──


def test_get_images_empty_path():
    assert get_images_from_folder("") == []


def test_get_images_nonexistent_path():
    with patch("os.path.exists", return_value=False):
        result = get_images_from_folder("/fake/path")
    assert result == []


def test_get_images_valid_folder():
    with patch("os.path.exists", return_value=True), \
         patch("os.path.isdir", return_value=True), \
         patch("os.listdir", return_value=["a.jpg", "b.png", "doc.txt", "c.webp"]), \
         patch("os.path.abspath", side_effect=lambda p: f"/abs{p}"):
        result = get_images_from_folder("/img")
    assert len(result) == 3
    assert any("a.jpg" in r for r in result)
    assert any("b.png" in r for r in result)
    assert any("c.webp" in r for r in result)
    assert not any("doc.txt" in r for r in result)


def test_get_images_filters_by_extension():
    with patch("os.path.exists", return_value=True), \
         patch("os.path.isdir", return_value=True), \
         patch("os.listdir", return_value=["photo.JPEG", "image.GIF", "readme.md"]), \
         patch("os.path.abspath", side_effect=lambda p: f"/abs/{p}"):
        result = get_images_from_folder("/img")
    assert len(result) == 2


def test_get_images_single_file():
    with patch("os.path.exists", return_value=True), \
         patch("os.path.isdir", return_value=False), \
         patch("os.path.isfile", return_value=True), \
         patch("os.path.abspath", side_effect=lambda p: f"/abs/{p}"):
        result = get_images_from_folder("/img/photo.jpg")
    assert len(result) == 1
    assert "/abs/" in result[0]


# ── sanitize_filename ──


def test_sanitize_normal_name():
    assert sanitize_filename("My Product") == "My Product"


def test_sanitize_removes_invalid_chars():
    result = sanitize_filename('test:file*name?')
    assert ":" not in result
    assert "*" not in result
    assert "?" not in result
    assert result == "testfilename"


def test_sanitize_empty_falls_back():
    assert sanitize_filename("") == "product"
    assert sanitize_filename("   ") == "product"
    assert sanitize_filename(":*/\\") == "product"


def test_sanitize_truncates_long_name():
    result = sanitize_filename("a" * 100, max_length=30)
    assert len(result) == 30


def test_sanitize_custom_max_length():
    result = sanitize_filename("Hello World", max_length=5)
    assert result == "Hello"


# ── fix_image_url ──


def test_fix_url_empty():
    assert fix_image_url("") == ""


def test_fix_url_none_input():
    assert fix_image_url(None) == ""


def test_fix_url_alicdn_unchanged():
    url = "//img.alicdn.com/abc/def.jpg"
    result = fix_image_url(url)
    assert result == "https:" + url


def test_fix_url_img_to_alicdn():
    url = "//img.test.com/photo.jpg"
    result = fix_image_url(url)
    assert "//img.alicdn.com" in result


def test_fix_url_strips_q50_jpg_webp():
    url = "//img.alicdn.com/photo_q50.jpg_.webp"
    result = fix_image_url(url)
    assert "_q50.jpg_.webp" not in result


def test_fix_url_strips_q50():
    url = "//img.alicdn.com/photo_q50.jpg"
    result = fix_image_url(url)
    assert "_q50" not in result.split("https:")[1]


def test_fix_url_size_replace():
    url = "//img.alicdn.com/photo_30x30.jpg"
    result = fix_image_url(url, size_replace=("_30x30", "_200x200"))
    assert "_30x30" not in result
    assert "_200x200" in result


def test_fix_url_adds_https():
    assert fix_image_url("//example.com/img.jpg").startswith("https://")
