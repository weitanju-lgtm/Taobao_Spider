import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import hashlib
import logging
import time

from scrapy.exceptions import DropItem

from data_processor.cleaner import clean_product
from data_processor.transformer import detect_brand, detect_category

logger = logging.getLogger(__name__)

# ---- 数据库 ----
try:
    from utils.db import insert_product
    DB_AVAILABLE = True
except Exception as e:
    DB_AVAILABLE = False
    logger.warning("数据库模块不可用，SQLitePipeline 将跳过存储: %s", e)

# ---- Redis ----
REDIS_AVAILABLE = False
_redis_client = None


def _try_connect_redis():
    """尝试连接 Redis，带重试。"""
    global REDIS_AVAILABLE, _redis_client
    try:
        import redis as _redis
        from utils.config import RedisConfig

        for attempt in range(1, RedisConfig.RETRY_TIMES + 1):
            try:
                _redis_client = _redis.Redis(
                    host=RedisConfig.HOST,
                    port=RedisConfig.PORT,
                    db=RedisConfig.DB,
                    password=RedisConfig.PASSWORD,
                    decode_responses=True,
                    socket_connect_timeout=5,
                    socket_timeout=5,
                )
                _redis_client.ping()
                REDIS_AVAILABLE = True
                logger.info("Pipeline Redis 连接成功")
                return
            except Exception as e:
                if attempt < RedisConfig.RETRY_TIMES:
                    logger.debug("Redis 连接重试 %d/%d: %s", attempt, RedisConfig.RETRY_TIMES, e)
                    time.sleep(RedisConfig.RETRY_DELAY)
        logger.warning("Pipeline Redis 不可用（已重试），DedupPipeline 将使用内存去重")
    except Exception as e:
        logger.warning("Pipeline Redis 初始化失败: %s", e)


_try_connect_redis()


class DataCleanPipeline:
    def process_item(self, item, spider):
        raw = dict(item)
        try:
            cleaned = clean_product(raw)
        except Exception as e:
            logger.error("数据清洗失败: %s, raw=%s", e, raw.get("name", ""))
            return item

        item["name"] = cleaned.get("name", raw.get("name", "未知商品"))
        item["price"] = cleaned.get("price_clean", 0)
        item["sales"] = cleaned.get("sales_clean", 0)
        item["location"] = cleaned.get("location_clean", "未知")
        item["shop"] = cleaned.get("shop", "店铺未知")
        try:
            item["brand"] = detect_brand(item.get("name", ""), item.get("shop", ""))
            item["category"] = detect_category(item.get("name", ""), item.get("keyword", ""))
        except Exception as e:
            logger.debug("品牌/分类检测失败: %s", e)
            item["brand"] = "未知品牌"
            item["category"] = "其他"
        return item


class DedupPipeline:
    def __init__(self):
        self._memory_set = set()

    def process_item(self, item, spider):
        name = item.get("name", "")
        dedup_key = hashlib.md5(name.encode()).hexdigest()

        if REDIS_AVAILABLE and _redis_client:
            try:
                if _redis_client.sismember(RedisConfig.DEDUP_SET_KEY, dedup_key):
                    raise DropItem(f"重复商品: {name}")
                _redis_client.sadd(RedisConfig.DEDUP_SET_KEY, dedup_key)
            except Exception as e:
                logger.debug("Redis 去重操作失败，回退内存: %s", e)
                if dedup_key in self._memory_set:
                    raise DropItem(f"重复商品: {name}")
                self._memory_set.add(dedup_key)
        else:
            if dedup_key in self._memory_set:
                raise DropItem(f"重复商品: {name}")
            self._memory_set.add(dedup_key)

        return item


# 需要 RedisConfig 引用
from utils.config import RedisConfig


class SQLitePipeline:
    def process_item(self, item, spider):
        if not DB_AVAILABLE:
            return item

        try:
            insert_product(
                name=item.get("name", "未知商品"),
                price=item.get("price", 0),
                sales=item.get("sales", 0),
                shop=item.get("shop", "店铺未知"),
                location=item.get("location", "未知"),
                keyword=item.get("keyword", ""),
                brand=item.get("brand", "未知品牌"),
                category=item.get("category", "其他"),
                product_url=item.get("product_url", ""),
                image_url=item.get("image_url", ""),
                crawl_time=item.get("crawl_time", ""),
            )
        except Exception as e:
            logger.error("数据库写入失败: %s, name=%s", e, item.get("name", ""))
            try:
                from utils.db import insert_crawl_log
                insert_crawl_log(None, "ERROR", f"数据库写入失败: {e}")
            except Exception:
                pass

        return item
