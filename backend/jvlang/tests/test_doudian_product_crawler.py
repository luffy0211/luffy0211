from jvlang.crawler.doudian_product_crawler import DoudianProductCrawler


def test_extract_product_id_from_labeled_row_text():
    text = "舒衣阁-兔子警官防蚊裤套装\n商品ID：3823391182931755366\n近30天销量 12"

    assert DoudianProductCrawler._extract_product_id_from_text(text) == "3823391182931755366"


def test_extract_product_id_from_data_row_key_like_text():
    assert DoudianProductCrawler._extract_product_id_from_text("3823391182931755366") == "3823391182931755366"


def test_extract_product_id_ignores_short_numbers():
    text = "近30天销量 152 库存 100 价格 39.9"

    assert DoudianProductCrawler._extract_product_id_from_text(text) == ""
