import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import SpiderConfig, RedisConfig

BOT_NAME = SpiderConfig.BOT_NAME
SPIDER_MODULES = ["scrapy_taobao.spiders"]
NEWSPIDER_MODULE = "scrapy_taobao.spiders"

ROBOTSTXT_OBEY = False
COOKIES_ENABLED = True

DOWNLOAD_DELAY = SpiderConfig.DOWNLOAD_DELAY
RANDOMIZE_DOWNLOAD_DELAY = True
CONCURRENT_REQUESTS = SpiderConfig.CONCURRENT_REQUESTS
CONCURRENT_REQUESTS_PER_DOMAIN = SpiderConfig.CONCURRENT_REQUESTS

RETRY_TIMES = SpiderConfig.RETRY_TIMES
RETRY_HTTP_CODES = SpiderConfig.RETRY_HTTP_CODES

DOWNLOAD_TIMEOUT = 180

ITEM_PIPELINES = {
    "scrapy_taobao.pipelines.DataCleanPipeline": 300,
    "scrapy_taobao.pipelines.DedupPipeline": 400,
    "scrapy_taobao.pipelines.SQLitePipeline": 600,
}

DOWNLOADER_MIDDLEWARES = {
    "scrapy.downloadermiddlewares.useragent.UserAgentMiddleware": None,
    "scrapy.downloadermiddlewares.retry.RetryMiddleware": None,
    "scrapy_taobao.middlewares.RandomUserAgentMiddleware": 400,
    "scrapy_taobao.middlewares.RetryMiddleware": 500,
    "scrapy_taobao.middlewares.CookieMiddleware": 550,
}

LOG_LEVEL = "INFO"
