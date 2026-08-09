import random
import logging

from fake_useragent import UserAgent

logger = logging.getLogger(__name__)


class RandomUserAgentMiddleware:
    def __init__(self):
        self.ua = UserAgent()

    @classmethod
    def from_crawler(cls, crawler):
        return cls()

    def process_request(self, request, spider):
        try:
            request.headers["User-Agent"] = self.ua.random
        except Exception:
            # fake-useragent 偶尔获取失败时的回退
            request.headers["User-Agent"] = (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )


class RetryMiddleware:
    def __init__(self, settings):
        self.max_retry_times = settings.getint("RETRY_TIMES", 3)
        self.retry_http_codes = set(
            int(x) for x in settings.getlist("RETRY_HTTP_CODES", [500, 502, 503, 504, 408, 429])
        )

    @classmethod
    def from_crawler(cls, crawler):
        return cls(crawler.settings)

    def process_response(self, request, response, spider):
        if response.status in self.retry_http_codes:
            retry_count = request.meta.get("retry_times", 0)
            if retry_count < self.max_retry_times:
                logger.warning(
                    "重试 %s (状态码=%d, 第%d次重试)",
                    request.url, response.status, retry_count + 1,
                )
                retryreq = request.copy()
                retryreq.meta["retry_times"] = retry_count + 1
                retryreq.dont_filter = True
                return retryreq
            else:
                logger.error("达到最大重试次数 (%d): %s", self.max_retry_times, request.url)
        return response

    def process_exception(self, request, exception, spider):
        retry_count = request.meta.get("retry_times", 0)
        if retry_count < self.max_retry_times:
            logger.warning(
                "重试 %s (异常=%s, 第%d次重试)",
                request.url, type(exception).__name__, retry_count + 1,
            )
            retryreq = request.copy()
            retryreq.meta["retry_times"] = retry_count + 1
            retryreq.dont_filter = True
            return retryreq
        else:
            logger.error("达到最大重试次数 (%d): %s, 异常=%s",
                         self.max_retry_times, request.url, type(exception).__name__)


class CookieMiddleware:
    def __init__(self):
        self.cookie_jar = {}
        logger.info("CookieMiddleware 已加载")

    @classmethod
    def from_crawler(cls, crawler):
        return cls()

    def process_request(self, request, spider):
        if self.cookie_jar:
            cookie_str = "; ".join(f"{k}={v}" for k, v in self.cookie_jar.items())
            request.headers["Cookie"] = cookie_str

    def process_response(self, request, response, spider):
        set_cookie = response.headers.getlist("Set-Cookie")
        for cookie in set_cookie:
            try:
                key_val = cookie.decode("utf-8").split(";")[0].strip()
                if "=" in key_val:
                    k, v = key_val.split("=", 1)
                    self.cookie_jar[k] = v
            except Exception:
                pass
        return response
