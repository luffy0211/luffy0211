import pytest
from unittest.mock import patch, MagicMock

from jvlang.utils.oss_upload import upload_first_image, cleanup_old_images


# ── upload_first_image ──


def test_upload_first_image_no_oss_key():
    with patch("jvlang.utils.oss_upload.OSS_KEY", ""), \
         patch("jvlang.utils.oss_upload.OSS_SECRET", "secret"):
        result = upload_first_image("/path/to/img.jpg", 1)
    assert result is None


def test_upload_first_image_no_oss_secret():
    with patch("jvlang.utils.oss_upload.OSS_KEY", "key"), \
         patch("jvlang.utils.oss_upload.OSS_SECRET", ""):
        result = upload_first_image("/path/to/img.jpg", 1)
    assert result is None


def test_upload_first_image_empty_path():
    with patch("jvlang.utils.oss_upload.OSS_KEY", "key"), \
         patch("jvlang.utils.oss_upload.OSS_SECRET", "secret"):
        result = upload_first_image("", 1)
    assert result is None


def test_upload_first_image_none_path():
    with patch("jvlang.utils.oss_upload.OSS_KEY", "key"), \
         patch("jvlang.utils.oss_upload.OSS_SECRET", "secret"):
        result = upload_first_image(None, 1)
    assert result is None


def test_upload_first_image_file_not_found():
    with patch("jvlang.utils.oss_upload.OSS_KEY", "key"), \
         patch("jvlang.utils.oss_upload.OSS_SECRET", "secret"), \
         patch("os.path.isfile", return_value=False):
        result = upload_first_image("/nonexistent.jpg", 1)
    assert result is None


def test_upload_first_image_success():
    mock_bucket = MagicMock()
    with patch("jvlang.utils.oss_upload.OSS_KEY", "key"), \
         patch("jvlang.utils.oss_upload.OSS_SECRET", "secret"), \
         patch("os.path.isfile", return_value=True), \
         patch("os.path.splitext", return_value=("/path/to/img", ".jpg")), \
         patch("jvlang.utils.oss_upload._bucket", return_value=mock_bucket), \
         patch("jvlang.utils.oss_upload.OSS_BUCKET_NAME", "my-bucket"):
        result = upload_first_image("/path/to/img.jpg", 42)
    assert result == "https://my-bucket.oss-cn-hangzhou.aliyuncs.com/products/42/main.jpg"
    mock_bucket.put_object_from_file.assert_called_once()


def test_upload_first_image_exception():
    mock_bucket = MagicMock()
    mock_bucket.put_object_from_file.side_effect = Exception("OSS error")
    with patch("jvlang.utils.oss_upload.OSS_KEY", "key"), \
         patch("jvlang.utils.oss_upload.OSS_SECRET", "secret"), \
         patch("os.path.isfile", return_value=True), \
         patch("os.path.splitext", return_value=("/path/to/img", ".png")), \
         patch("jvlang.utils.oss_upload._bucket", return_value=mock_bucket):
        result = upload_first_image("/path/to/img.png", 1)
    assert result is None


# ── cleanup_old_images ──


def test_cleanup_old_images_no_oss_key():
    with patch("jvlang.utils.oss_upload.OSS_KEY", ""):
        result = cleanup_old_images()
    assert result == 0


def test_cleanup_old_images_no_oss_secret():
    with patch("jvlang.utils.oss_upload.OSS_KEY", "key"), \
         patch("jvlang.utils.oss_upload.OSS_SECRET", ""):
        result = cleanup_old_images()
    assert result == 0


def test_cleanup_old_images_handles_list_object_list_pattern():
    mock_bucket = MagicMock()
    old_obj = MagicMock()
    old_obj.key = "products/123/main.jpg"
    old_obj.last_modified = 1000000000

    mock_bucket.list_objects.return_value = MagicMock(object_list=[old_obj])

    with patch("jvlang.utils.oss_upload.OSS_KEY", "key"), \
         patch("jvlang.utils.oss_upload.OSS_SECRET", "secret"), \
         patch("jvlang.utils.oss_upload._bucket", return_value=mock_bucket):
        result = cleanup_old_images(before_days=7)

    assert result == 0


def test_cleanup_old_images_exception():
    mock_bucket = MagicMock()
    mock_bucket.list_objects.side_effect = Exception("OSS error")

    with patch("jvlang.utils.oss_upload.OSS_KEY", "key"), \
         patch("jvlang.utils.oss_upload.OSS_SECRET", "secret"), \
         patch("jvlang.utils.oss_upload._bucket", return_value=mock_bucket):
        result = cleanup_old_images()

    assert result == 0
