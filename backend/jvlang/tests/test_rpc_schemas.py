"""RPC 参数 Pydantic 验证测试"""
import pytest
from jvlang.agent_rpc.rpc_schemas import validate_rpc, SCHEMA_MAP


class TestRpcSchemas:
    def test_crawl_url_valid(self):
        result = validate_rpc("crawl_url", {"url": "https://example.com", "account_name": "czy"})
        assert result["url"] == "https://example.com"
        assert result["source"] == ""
        assert result["account_name"] == "czy"
        assert result["browser_mode"] == "foreground"

    def test_crawl_url_missing_url(self):
        with pytest.raises(Exception):
            validate_rpc("crawl_url", {})

    def test_upload_batch_empty_items(self):
        with pytest.raises(Exception):
            validate_rpc("upload_batch", {"platform": "weixin", "items": []})

    def test_upload_batch_valid(self):
        result = validate_rpc("upload_batch", {
            "platform": "weixin",
            "items": [{"title": "test", "price": "39"}],
        })
        assert result["platform"] == "weixin"
        assert len(result["items"]) == 1
        assert result["browser_mode"] == "foreground"

    def test_selection_defaults_foreground(self):
        result = validate_rpc("3e3e_selection", {"account_name": "czy"})
        assert result["account_name"] == "czy"
        assert result["browser_mode"] == "foreground"

    def test_batch_generate_missing_key(self):
        with pytest.raises(Exception):
            validate_rpc("batch_generate", {
                "clothing_folder": "/tmp",
                "ref_folder": "/tmp/refs",
            })

    def test_batch_generate_uses_fixed_concurrency(self):
        result = validate_rpc("batch_generate", {
            "clothing_folder": "/tmp/clothes",
            "ref_folder": "/tmp/refs",
            "api_key": "test-key",
        })
        assert result["concurrency"] == 5
        assert result["output_dir"] == ""

    def test_seedance_defaults(self):
        result = validate_rpc("seedance_video", {
            "model_image_path": "/tmp/img.png",
            "dance_video_path": "/tmp/video.mp4",
            "api_key": "test-key",
        })
        assert result["ratio"] == "9:16"
        assert result["duration"] == 5
        assert result["output_dir"] == ""

    def test_unknown_method_pass_through(self):
        result = validate_rpc("unknown_method", {"foo": "bar"})
        assert result == {"foo": "bar"}

    def test_schema_map_coverage(self):
        assert "crawl_url" in SCHEMA_MAP
        assert "upload_batch" in SCHEMA_MAP
        assert "3e3e_selection" in SCHEMA_MAP
        assert "batch_generate" in SCHEMA_MAP
        assert "seedance_video" in SCHEMA_MAP
