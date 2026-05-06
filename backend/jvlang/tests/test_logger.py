import logging
from datetime import datetime as real_datetime
from unittest.mock import patch, MagicMock

from jvlang.utils.logger import setup_logger, LOG_DIR


def test_setup_logger_defaults():
    with patch("os.makedirs"), \
         patch("logging.FileHandler") as mock_fh, \
         patch("jvlang.utils.logger.datetime") as mock_dt:
        mock_dt.now.return_value = real_datetime(2026, 5, 6)

        logger = setup_logger()

        assert logger.name == "app"
        assert logger.level == logging.INFO
        assert len(logger.handlers) == 2


def test_setup_logger_custom_name_and_level():
    with patch("os.makedirs"), \
         patch("logging.FileHandler") as mock_fh, \
         patch("jvlang.utils.logger.datetime") as mock_dt:
        mock_dt.now.return_value = real_datetime(2026, 5, 6)

        logger = setup_logger(name="custom_module", level=logging.DEBUG)

        assert logger.name == "custom_module"
        assert logger.level == logging.DEBUG
        stream_h = [h for h in logger.handlers if isinstance(h, logging.StreamHandler)]
        assert len(stream_h) == 1
        assert stream_h[0].level == logging.DEBUG
        mock_fh.assert_called_once()
        mock_fh.return_value.setLevel.assert_called_once_with(logging.DEBUG)


def test_setup_logger_warning_level():
    with patch("os.makedirs"), \
         patch("logging.FileHandler") as mock_fh, \
         patch("jvlang.utils.logger.datetime") as mock_dt:
        mock_dt.now.return_value = real_datetime(2026, 5, 6)

        logger = setup_logger(name="warn_test", level=logging.WARNING)

        assert logger.level == logging.WARNING


def test_setup_logger_returns_existing_logger():
    with patch("os.makedirs"), \
         patch("logging.FileHandler") as mock_fh, \
         patch("jvlang.utils.logger.datetime") as mock_dt:
        mock_dt.now.return_value = real_datetime(2026, 5, 6)

        logger1 = setup_logger(name="persistent_logger", level=logging.ERROR)
        handler_count = len(logger1.handlers)

        logger2 = setup_logger(name="persistent_logger", level=logging.INFO)

        assert logger2 is logger1
        assert len(logger2.handlers) == handler_count
        assert logger2.level == logging.ERROR


def test_setup_logger_creates_log_dir():
    with patch("os.makedirs") as mock_makedirs, \
         patch("logging.FileHandler") as mock_fh, \
         patch("jvlang.utils.logger.datetime") as mock_dt:
        mock_dt.now.return_value = real_datetime(2026, 5, 6)

        setup_logger(name="dir_test")

        mock_makedirs.assert_called_once_with(LOG_DIR, exist_ok=True)


def test_setup_logger_file_handler_encoding():
    with patch("os.makedirs"), \
         patch("logging.FileHandler") as mock_fh_class, \
         patch("jvlang.utils.logger.datetime") as mock_dt:
        mock_dt.now.return_value = real_datetime(2026, 5, 6)

        setup_logger(name="encoding_test")

        mock_fh_class.assert_called_once()
        assert mock_fh_class.call_args[1].get("encoding") == "utf-8"


def test_setup_logger_handlers_have_formatter():
    with patch("os.makedirs"), \
         patch("logging.FileHandler") as mock_fh, \
         patch("jvlang.utils.logger.datetime") as mock_dt:
        mock_dt.now.return_value = real_datetime(2026, 5, 6)

        logger = setup_logger(name="fmt_test")

        for handler in logger.handlers:
            assert handler.formatter is not None
