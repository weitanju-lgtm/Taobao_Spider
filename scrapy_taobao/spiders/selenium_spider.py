"""
Selenium 爬虫 — selenium-stealth + CDP 隐身对抗淘宝反爬。
使用 async def start() 对接 Scrapy 2.13+ 引擎，阻塞操作在线程池执行。
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import asyncio
import re
import json
import random
import urllib.parse
import shutil
import tempfile
import time
import logging
from datetime import datetime

import scrapy
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium_stealth import stealth

from scrapy_taobao.items import TaobaoProductItem
from scrapy_taobao.settings import SpiderConfig

logger = logging.getLogger(__name__)

# 默认 Chrome 用户数据目录
DEFAULT_PROFILE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data", "chrome_profile",
)
os.makedirs(DEFAULT_PROFILE_DIR, exist_ok=True)


class SeleniumTaobaoSpider(scrapy.Spider):
    """使用 selenium-stealth + CDP 隐身的淘宝爬虫。

    隐身层次：
    1. selenium-stealth 修补 JS 指纹（navigator/webdriver/chrome/chrome.runtime）
    2. CDP Page.addScriptToEvaluateOnNewDocument 注入反检测脚本
    3. excludeSwitches + useAutomationExtension 去除命令行标记
    4. 持久化 Chrome profile 保留登录态
    """

    name = "taobao_selenium"

    def __init__(self, keywords=None, max_pages=None,
                 driver_path=None, profile_dir=None, login_wait=None,
                 browser=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if keywords:
            self.keywords = [k.strip() for k in keywords.split(",")]
        else:
            self.keywords = SpiderConfig.DEFAULT_KEYWORDS
        self.max_pages = int(max_pages) if max_pages else SpiderConfig.MAX_PAGES
        self.driver_path = driver_path or None
        self.profile_dir = profile_dir or DEFAULT_PROFILE_DIR
        self.login_wait = int(login_wait) if login_wait else 30
        self.browser = browser or 'chrome'

        logger.info(
            "SeleniumTaobaoSpider 初始化: keywords=%s, max_pages=%d, profile=%s, browser=%s",
            self.keywords, self.max_pages, self.profile_dir, self.browser,
        )

    # ===== 浏览器生命周期 =====

    def _is_driver_alive(self, driver):
        """检查浏览器窗口是否仍然打开。"""
        try:
            driver.window_handles
            return True
        except Exception:
            return False

    def _create_driver(self):
        options = Options()
        options.add_argument(f"--user-data-dir={self.profile_dir}")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
        options.add_experimental_option("useAutomationExtension", False)
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--start-maximized")
        prefs = {
            "profile.managed_default_content_settings.images": 1,
            "profile.default_content_setting_values.notifications": 2,
        }
        options.add_experimental_option("prefs", prefs)

        if self.driver_path and os.path.exists(self.driver_path):
            service = Service(executable_path=self.driver_path)
            driver = webdriver.Chrome(service=service, options=options)
        else:
            driver = webdriver.Chrome(options=options)

        # selenium-stealth: 修补 navigator/webdriver/chrome/chrome.runtime 等 JS 指纹
        stealth(
            driver,
            languages=["zh-CN", "zh", "en"],
            vendor="Google Inc.",
            platform="Win32",
            webgl_vendor="Intel Inc.",
            renderer="Intel Iris OpenGL Engine",
            fix_hairline=True,
        )

        # CDP 补充注入：在每次页面加载前执行，覆盖 stealth 未处理的检测点
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
            "source": """
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                window.chrome = {runtime: {}, loadTimes: function() {}, csi: function() {}, app: {}};
                const originalQuery = window.navigator.permissions.query;
                window.navigator.permissions.query = (parameters) => (
                    parameters.name === 'notifications' ?
                    Promise.resolve({state: Notification.permission}) :
                    originalQuery(parameters)
                );
                Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
                Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh', 'en']});
            """
        })

        logger.info("Chrome 已启动 (selenium-stealth + CDP)")
        return driver

    # ===== 登录与反爬检测 =====

    def _check_login_required(self, driver):
        try:
            page_source = driver.page_source
            current_url = driver.current_url

            if "deny" in current_url or "punish" in current_url:
                return "blocked"

            indicators = ["亲，请登录", "请登录", "login-container", "登录淘宝", "扫码登录"]
            for ind in indicators:
                if ind in page_source:
                    return "login"
            try:
                els = driver.find_elements(By.CSS_SELECTOR, ".login-form, .sign-form, .login-dialog")
                if els:
                    return "login"
            except Exception:
                pass
        except Exception as e:
            logger.debug("登录检测异常: %s", e)
        return None

    # ===== 商品定位 =====

    def _find_product_items(self, driver):
        """使用多层选择器定位商品卡片，包含通用回退策略。"""
        selectors = [
            # 淘宝搜索结果页常见商品卡片选择器
            '.doubleCardWrapperAdapt--mEcC7olq',
            '.Content--contentInner--QVTc000',
            '.Card--doubleCard--ZP6LFIa4',
            'div[class*="Card--doubleCard"]',
            'div[class*="doubleCardWrapper"]',
            'div[class*="Content--contentInner"]',
            '.J_MouserOnverReq',
            'div[data-spm-anchor-id]',
            # 更通用的回退选择器
            'div[class*="searchItem"]',
            'div[class*="item"][class*="card"]',
            '[class*="card-wrapper"]',
            '[class*="product-card"]',
        ]
        all_items = []
        for selector in selectors:
            try:
                items = driver.find_elements(By.CSS_SELECTOR, selector)
                if items:
                    all_items.extend(items)
            except Exception as e:
                logger.debug("选择器 %s 匹配失败: %s", selector, e)

        unique_items = []
        seen = set()
        for item in all_items:
            try:
                item_id = (item.get_attribute('data-spm-act-id') or
                          item.get_attribute('id') or
                          item.text[:50] if item.text else str(id(item)))
                if item_id not in seen:
                    seen.add(item_id)
                    unique_items.append(item)
            except Exception:
                unique_items.append(item)
        return unique_items

    def _find_product_items_fallback(self, driver):
        """终极回退：通过商品链接反查父级卡片。"""
        try:
            links = driver.find_elements(
                By.CSS_SELECTOR,
                'a[href*="item.taobao.com"], a[href*="detail.tmall.com"]'
            )
            items = []
            for link in links:
                try:
                    parent = link.find_element(
                        By.XPATH,
                        './ancestor::div[contains(@class, "card") or '
                        'contains(@class, "item") or contains(@class, "double") '
                        'or contains(@class, "wrapper")]'
                    )
                    items.append(parent)
                except Exception:
                    items.append(link)
            return items[:50]
        except Exception as e:
            logger.debug("回退选择器异常: %s", e)
            return []

    # ===== 翻页 =====

    def _go_to_next_page(self, driver, page):
        """尝试多种方式翻到下一页，返回是否成功。"""
        logger.info("翻到第 %d 页...", page)

        # 方案 A: 精确选择器
        try:
            next_btn = driver.find_element(
                By.CSS_SELECTOR, 'button.next-pagination-item.next-next')
            if next_btn.is_displayed() and next_btn.is_enabled():
                next_btn.click()
                logger.info("点击了 button.next-next")
                time.sleep(random.uniform(5, 8))
                return True
        except Exception:
            pass

        # 方案 B: 文字匹配
        try:
            for btn in driver.find_elements(
                By.XPATH, "//*[text()='下一页' or text()='下页']"):
                if btn.is_displayed():
                    btn.click()
                    logger.info("点击了 text='下一页'")
                    time.sleep(random.uniform(5, 8))
                    return True
        except Exception:
            pass

        # 方案 C: aria-label
        try:
            for btn in driver.find_elements(
                By.CSS_SELECTOR, '[aria-label*="下一页"]'):
                if btn.is_displayed() and btn.is_enabled():
                    btn.click()
                    logger.info("点击了 aria-label=下一页")
                    time.sleep(random.uniform(5, 8))
                    return True
        except Exception:
            pass

        # 方案 D: 通用分页器按钮
        try:
            for btn in driver.find_elements(
                By.CSS_SELECTOR, '.pagination-next:not(.disabled), '
                '[class*="pagination"] button:last-child, '
                '.next-pagination-item:last-child'):
                if btn.is_displayed() and btn.is_enabled():
                    btn.click()
                    logger.info("点击了通用分页按钮")
                    time.sleep(random.uniform(5, 8))
                    return True
        except Exception:
            pass

        return False

    # ===== 滚动加载 =====

    def _scroll_to_load(self, driver):
        """多轮渐进滚动 + 随机停顿，触发淘宝懒加载。"""
        for round_idx in range(5):
            try:
                current_scroll = 0
                while current_scroll < 3000:
                    driver.execute_script(f"window.scrollTo(0, {current_scroll})")
                    current_scroll += random.randint(400, 800)
                    time.sleep(random.uniform(0.3, 0.8))
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
            except Exception as e:
                logger.debug("滚动异常 (round %d): %s", round_idx, e)
                break
            time.sleep(random.uniform(1.2, 2.0))
            try:
                driver.execute_script("window.scrollTo(0, 300)")
                time.sleep(0.5)
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
            except Exception:
                pass
            time.sleep(random.uniform(0.8, 1.5))

    def _handle_login_or_block(self, driver, check_result):
        """处理登录或反爬拦截，返回是否可继续爬取。"""
        if check_result == "blocked":
            logger.warning(
                "\n" + "=" * 60 + "\n"
                "检测到淘宝反爬拦截！请在浏览器中手动完成滑动验证。\n"
                "等待 %d 秒（请勿关闭浏览器）...\n" + "=" * 60,
                self.login_wait,
            )
            waited = 0
            check_interval = 5
            while waited < self.login_wait:
                time.sleep(check_interval)
                waited += check_interval
                if not self._is_driver_alive(driver):
                    logger.warning("浏览器窗口被关闭")
                    return False
                if self._check_login_required(driver) is None:
                    logger.info("验证已通过！继续爬取")
                    return True
            logger.warning("验证超时，跳过当前关键词")
            return False

        if check_result == "login":
            logger.warning(
                "\n" + "=" * 60 + "\n"
                "需要登录淘宝账号！请在浏览器窗口中手动登录。\n"
                "等待 %d 秒（请勿关闭浏览器窗口）...\n" + "=" * 60,
                self.login_wait,
            )
            waited = 0
            check_interval = 5
            while waited < self.login_wait:
                time.sleep(check_interval)
                waited += check_interval
                if not self._is_driver_alive(driver):
                    logger.warning("浏览器窗口被关闭，登录中断")
                    return False
                if not self._check_login_required(driver):
                    logger.info("检测到登录已完成！")
                    break

            if not self._is_driver_alive(driver):
                return False

            try:
                driver.refresh()
                time.sleep(5)
            except Exception as e:
                logger.error("刷新页面失败: %s", e)
                return False

            if self._check_login_required(driver):
                logger.warning("登录未完成，跳过当前关键词")
                return False

        return True

    # ===== 核心爬取入口 (start) =====

    async def start(self):
        """Scrapy 2.13+ 入口：在线程池中运行 Selenium 爬取，yield Item。

        将同步 Selenium 操作封装在 asyncio.to_thread 中以避免阻塞
        Scrapy 的事件循环，收集所有 Item 后通过 async generator 逐个产出。
        """
        def _sync_crawl():
            return list(self._start_requests_sync())

        items = await asyncio.to_thread(_sync_crawl)
        for item in items:
            yield item

    def _start_requests_sync(self):
        """同步 Selenium 爬取核心逻辑（在线程中运行）。"""
        driver = None
        temp_dir = None

        try:
            profile_exists = os.path.exists(self.profile_dir) and os.listdir(self.profile_dir)
            use_temp = not profile_exists

            if use_temp:
                temp_dir = tempfile.mkdtemp(prefix="chrome_temp_")
                self.profile_dir = temp_dir
                logger.info("首次运行，使用临时 profile: %s", temp_dir)
            else:
                logger.info("使用已有 profile: %s", self.profile_dir)

            driver = self._create_driver()
            logger.info("Chrome 浏览器已启动")

            for keyword in self.keywords:
                if not self._is_driver_alive(driver):
                    logger.error("浏览器窗口已关闭，爬取中止")
                    break

                encoded = urllib.parse.quote(keyword)
                search_url = f"https://s.taobao.com/search?q={encoded}"
                logger.info("访问: %s", search_url)
                try:
                    driver.get(search_url)
                except Exception as e:
                    logger.error("页面加载失败，爬取中止: %s", e)
                    break
                time.sleep(5)

                check_result = self._check_login_required(driver)
                if check_result and not self._handle_login_or_block(driver, check_result):
                    if not self._is_driver_alive(driver):
                        break
                    continue

                # 逐页爬取
                for page in range(1, self.max_pages + 1):
                    if not self._is_driver_alive(driver):
                        break

                    if page > 1:
                        if not self._go_to_next_page(driver, page):
                            logger.warning("第 %d 页跳转失败，爬取中止", page)
                            break

                    logger.info("爬取第 %d 页...", page)
                    time.sleep(random.uniform(3, 5))

                    self._scroll_to_load(driver)

                    # 等待商品出现
                    try:
                        WebDriverWait(driver, 8).until(
                            lambda d: len(self._find_product_items(d)) > 0 or
                                      len(self._find_product_items_fallback(d)) > 0
                        )
                    except Exception:
                        time.sleep(2)

                    items = self._find_product_items(driver)
                    if not items:
                        items = self._find_product_items_fallback(driver)
                    if not items:
                        logger.warning("第 %d 页未找到商品", page)
                        continue

                    logger.info("第 %d 页找到 %d 个商品", page, len(items))
                    page_count = 0
                    for i, item in enumerate(items):
                        try:
                            item_data = self._parse_product_item(item, keyword)
                            if item_data and item_data.get("name") != "未知商品":
                                ti = TaobaoProductItem()
                                ti["name"] = item_data["name"]
                                ti["price"] = item_data["price"]
                                ti["sales"] = item_data["sales"]
                                ti["shop"] = item_data["shop"]
                                ti["location"] = item_data.get("location", "")
                                ti["keyword"] = keyword
                                ti["page"] = page
                                ti["product_url"] = item_data.get("product_url", "")
                                ti["image_url"] = item_data.get("image_url", "")
                                ti["crawl_time"] = datetime.now().isoformat()
                                page_count += 1
                                yield ti
                        except Exception as e:
                            logger.debug("解析商品 #%d 失败: %s", i, e)
                            continue

                        if i < len(items) - 1:
                            time.sleep(random.uniform(0.3, 1.0))

                    logger.info("第 %d 页完成：成功解析 %d 个商品", page, page_count)

                    # 页间休息
                    if page < self.max_pages:
                        delay = random.uniform(10, 20)
                        logger.info("等待 %.0f 秒后翻页...", delay)
                        time.sleep(delay)

        except Exception as e:
            logger.error("爬取出错: %s", e, exc_info=True)
        finally:
            if driver:
                try:
                    if self._is_driver_alive(driver):
                        driver.quit()
                except Exception as e:
                    logger.debug("关闭 driver 时出错: %s", e)
            if temp_dir:
                try:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                except Exception as e:
                    logger.debug("清理临时目录失败: %s", e)

    # ===== 解析函数 =====

    def _parse_product_item(self, item, search_keyword):
        try:
            html = item.get_attribute('outerHTML')
            text = item.text
            return {
                "name": self._parse_name(html, text, search_keyword),
                "price": self._parse_price(html, text),
                "sales": self._parse_sales(html, text),
                "shop": self._parse_shop(item, html, text),
                "location": self._parse_location(html, text),
                "product_url": self._parse_product_url(html),
                "image_url": self._parse_image_url(html),
            }
        except Exception as e:
            logger.debug("_parse_product_item 异常: %s", e)
            return None

    @staticmethod
    def _parse_name(html, text, search_keyword):
        try:
            for pattern in [r'title="([^"]*)"', r'data-title="([^"]*)"', r'alt="([^"]*)"']:
                for match in re.findall(pattern, html):
                    if match and len(match.strip()) > 10:
                        if search_keyword and search_keyword in match:
                            return match.strip()
                        elif not search_keyword:
                            return match.strip()
            for pattern in [
                r'<[^>]*class="[^"]*title[^"]*"[^>]*>([^<]*)</',
                r'<span[^>]*>([^<]*)</span>',
            ]:
                for match in re.findall(pattern, html, re.IGNORECASE | re.DOTALL):
                    clean = re.sub(r"<[^>]+>", "", match)
                    if clean and len(clean.strip()) > 10:
                        if search_keyword and search_keyword in clean:
                            return clean.strip()
                        elif not search_keyword:
                            return clean.strip()
            lines = text.split("\n")
            if search_keyword:
                kw_lines = [l.strip() for l in lines if search_keyword in l and len(l.strip()) > 10]
                if kw_lines:
                    return max(kw_lines, key=len)
            valid = [l.strip() for l in lines if len(l.strip()) > 10]
            if valid:
                return max(valid, key=len)
        except Exception:
            pass
        return "未知商品"

    @staticmethod
    def _parse_price(html, text):
        m = re.search(r"[¥￥]\s*([\d,]+\.?\d*)", text)
        if m:
            return f"¥{m.group(1).replace(',', '')}"
        m = re.search(
            r'<div class="priceInt--[^"]*">(\d+)</div>\s*<div class="priceFloat--[^"]*">(\.\d+)</div>',
            html,
        )
        if m:
            return f"¥{m.group(1)}{m.group(2)}"
        m = re.search(r'<div class="priceInt--[^"]*">(\d+)</div>', html)
        if m:
            return f"¥{m.group(1)}"
        # 更通用的回退
        m = re.search(r'(\d+\.?\d*)', text)
        if m and float(m.group(1)) > 0:
            return f"¥{m.group(1)}"
        return "价格未知"

    @staticmethod
    def _parse_sales(html, text):
        try:
            for pattern in [
                r'<span class="realSales--[^"]*">([^<]*)</span>',
                r'<span[^>]*class="[^"]*deal-cnt[^"]*"[^>]*>([^<]*)</span>',
                r'<span[^>]*>(\d+)\s*人付款</span>',
                r'<span[^>]*>销量\s*(\d+)</span>',
                r'<span[^>]*>月销\s*(\d+)</span>',
                r'data-sales="([^"]*)"',
                r'data-volume="([^"]*)"',
            ]:
                for match in re.findall(pattern, html, re.IGNORECASE):
                    if match and re.search(r"\d", match):
                        return match.strip()
            for pattern in [
                r"(\d+)\s*人付款",
                r"销量\s*(\d+)", r"月销\s*(\d+)",
                r"付款人数\s*(\d+)", r"(\d+)\s*笔交易",
                r"已售\s*(\d+)", r"成交\s*(\d+)",
            ]:
                for match in re.findall(pattern, text, re.IGNORECASE):
                    if match and re.search(r"\d", match):
                        return match.strip()
        except Exception:
            pass
        return "销量未知"

    @staticmethod
    def _parse_shop(item, html, text):
        try:
            for selector in [
                '.shopNameText--DmtlsDKm', '.shopName--hdF527QA',
                '.shopTextWrapper--wnaupS78', '.shopName', '.shop-info',
                '[class*="shopName"]', '[class*="shop"]',
            ]:
                try:
                    for el in item.find_elements(By.CSS_SELECTOR, selector):
                        t = el.text.strip()
                        if t and 1 < len(t) < 50:
                            return t
                except Exception:
                    continue
            for pattern in [
                r'<span class="shopNameText--[^"]*">([^<]*)</span>',
                r'<[^>]*class="[^"]*shopName[^"]*"[^>]*>([^<]*)</',
                r"店铺[：:]\s*([^\s<]+)",
            ]:
                for match in re.findall(pattern, html):
                    if match and 1 < len(match.strip()) < 50:
                        return match.strip()
            for line in text.split("\n"):
                line = line.strip()
                if any(k in line for k in ["旗舰店", "专卖店", "专营店", "店铺"]) and len(line) < 30:
                    name = re.sub(r"^[店铺：:\s]*", "", line)
                    if name and len(name) > 1:
                        return name
        except Exception:
            pass
        return "店铺未知"

    @staticmethod
    def _parse_location(html, text):
        try:
            for pattern in [
                r'<div class="procity--[^"]*">.*?<span>([^<]*)</span>',
                r"<span[^>]*>([^<]*[省市])</span>",
                r"发货地[：:]\s*([^\s<]+)",
            ]:
                for match in re.findall(pattern, html):
                    if match and len(match.strip()) > 0:
                        return match.strip()
            cities = [
                "上海", "北京", "广州", "深圳", "杭州", "成都", "武汉", "南京", "重庆",
                "苏州", "东莞", "佛山", "珠海", "中山", "惠州", "宁波", "温州", "嘉兴",
                "金华", "绍兴", "无锡", "常州", "南通", "徐州", "扬州", "长沙", "郑州",
                "西安", "合肥", "福州", "厦门", "泉州", "南昌", "昆明", "贵阳", "太原",
                "沈阳", "大连", "长春", "哈尔滨", "济南", "青岛", "烟台", "南宁", "海口",
                "石家庄", "兰州", "西宁", "银川", "拉萨", "乌鲁木齐", "呼和浩特", "包头",
                "廊坊", "保定", "唐山", "秦皇岛", "邯郸", "洛阳", "开封", "芜湖", "九江",
                "宜昌", "襄阳", "岳阳", "株洲", "柳州", "桂林", "绵阳", "宜宾", "遵义",
            ]
            for line in text.split("\n"):
                if any(city in line for city in cities):
                    return line.strip()
        except Exception:
            pass
        return ""

    @staticmethod
    def _parse_product_url(html):
        m = re.search(r'href="(//item\.taobao\.com[^"]*)"', html)
        if m:
            return "https:" + m.group(1)
        m = re.search(r'href="(//detail\.tmall\.com[^"]*)"', html)
        if m:
            return "https:" + m.group(1)
        return ""

    @staticmethod
    def _parse_image_url(html):
        m = re.search(r'src="(//[^"]*\.(?:jpg|png|jpeg|webp)[^"]*)"', html)
        if m:
            return "https:" + m.group(1)
        m = re.search(r'data-src="(//[^"]*\.(?:jpg|png|jpeg|webp)[^"]*)"', html)
        if m:
            return "https:" + m.group(1)
        return ""
