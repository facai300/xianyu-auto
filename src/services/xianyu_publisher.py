import asyncio
import os
import datetime
from typing import Optional, List, Dict, Any, Callable
from playwright.async_api import async_playwright, BrowserContext, Page
from src.config import CONFIG
from src.logger import logger


class XianyuPublisherNotInitialized(Exception):
    pass


PROFILE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "xianyu_profile")
QR_PATH = os.path.join(os.path.dirname(PROFILE_DIR), "xianyu_qr.png")
_publisher_instance = None


class XianyuPublisherService:
    def __init__(self):
        self._playwright = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._ready = False
        self._logged_in = False

    async def start(self, screenshot_callback: Optional[Callable] = None,
                    refresh_callback: Optional[Callable] = None) -> bool:
        try:
            self._playwright = await async_playwright().start()
            chrome_path = os.path.expanduser("~/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome")
            if not os.path.exists(chrome_path):
                chrome_path = None

            os.makedirs(PROFILE_DIR, exist_ok=True)
            self._context = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=PROFILE_DIR, headless=False,
                executable_path=chrome_path,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
                viewport={"width": 1280, "height": 900}, locale="zh-CN",
                timezone_id="Asia/Shanghai",
                user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
            )
            self._page = await self._context.new_page()

            await self._page.goto("https://www.goofish.com/publish", wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(5)
            self._logged_in = await self._check_login()
            self._ready = True

            if not self._logged_in:
                logger.info("Taking screenshot for QR login...")
                await asyncio.sleep(2)
                try:
                    await self._page.screenshot(path=QR_PATH, full_page=False)
                    if screenshot_callback:
                        await screenshot_callback(QR_PATH)
                except Exception:
                    pass
                asyncio.create_task(self._wait_for_login(refresh_callback))

            logger.info(f"Xianyu ready. Logged in: {self._logged_in}")
            return True
        except Exception as e:
            logger.error(f"Start failed: {e}", exc_info=True)
            await self._cleanup()
            raise

    async def _check_login(self) -> bool:
        try:
            text = await self._page.text_content("body")
            if text and "立即登录" not in text:
                return True
            cookies = await self._context.cookies()
            return any("havana" in c.get("name", "").lower() for c in cookies)
        except Exception:
            return False

    async def _wait_for_login(self, refresh_callback: Optional[Callable] = None):
        deadline = datetime.datetime.now() + datetime.timedelta(seconds=600)
        while datetime.datetime.now() < deadline:
            await asyncio.sleep(70)
            try:
                await self._page.goto("https://www.goofish.com/publish", wait_until="domcontentloaded", timeout=30000)
                await asyncio.sleep(4)
                text = await self._page.text_content("body")
                if text and "立即登录" not in text:
                    self._logged_in = True
                    logger.info("Login confirmed!")
                    if refresh_callback:
                        try:
                            await refresh_callback("LOGIN_SUCCESS")
                        except Exception:
                            pass
                    return
                logger.info("Not logged in, refreshing screenshot...")
                await self._page.screenshot(path=QR_PATH, full_page=False)
                if refresh_callback:
                    await refresh_callback(QR_PATH)
            except Exception as e:
                logger.warning(f"Login check error: {e}")

    async def publish_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        if not self._ready or not self._page:
            raise XianyuPublisherNotInitialized("Browser not ready")
        page = self._page
        title = item.get("title", "")
        price = item.get("price", "")
        desc = item.get("description", "")

        try:
            await page.goto("https://www.goofish.com/publish", wait_until="domcontentloaded")
            await asyncio.sleep(6)

            # Fill form
            await page.evaluate("""(d) => {
                const eds = document.querySelectorAll('div[contenteditable="true"]');
                if (eds.length > 0) { eds[0].focus(); eds[0].innerText = d.title;
                    ['input','change','blur'].forEach(e => eds[0].dispatchEvent(new Event(e,{bubbles:true}))); }
                const ps = document.querySelectorAll('input.ant-input[placeholder="0.00"]');
                if (ps.length > 0) {
                    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
                    set.call(ps[0], d.price);
                    ['input','change','blur'].forEach(e => ps[0].dispatchEvent(new Event(e,{bubbles:true})));
                    if (ps.length > 1) { set.call(ps[1], d.price);
                        ['input','change','blur'].forEach(e => ps[1].dispatchEvent(new Event(e,{bubbles:true}))); }
                }
                if (d.desc && eds.length > 1) { eds[1].focus(); eds[1].innerText = d.desc;
                    ['input','change','blur'].forEach(e => eds[1].dispatchEvent(new Event(e,{bubbles:true}))); }
                const sel = document.querySelector('[class*="ant-select-selector"]');
                if (sel) sel.click();
            }""", {"title": title, "price": price, "desc": desc})
            await asyncio.sleep(3)
            await page.evaluate("""() => { const opt = document.querySelector('[class*="ant-select-item-option"]'); if (opt) opt.click(); }""")
            await asyncio.sleep(2)

            # Upload images
            images = item.get("images", [])
            if images:
                valid = [p for p in images if os.path.exists(p)]
                if valid:
                    for sel in ['input[type="file"]', 'input[accept*="image"]']:
                        fi = await page.query_selector(sel)
                        if fi:
                            try:
                                await fi.set_input_files(valid)
                                break
                            except:
                                pass
                    await asyncio.sleep(5)

            # Click publish with retry
            for attempt in range(3):
                clicked = await self._click_publish()
                if clicked:
                    break
                logger.warning(f"Retry fill #{attempt+1}")
                await page.evaluate("""(d) => {
                    const eds = document.querySelectorAll('div[contenteditable="true"]');
                    if (eds.length > 0) { eds[0].focus(); eds[0].innerText = d.title;
                        ['input','change','blur'].forEach(e => eds[0].dispatchEvent(new Event(e,{bubbles:true}))); }
                }""", {"title": title, "price": price})
                await asyncio.sleep(3)

            await asyncio.sleep(8)
            url_after = page.url
            result = {"success": "publish" not in url_after, "title": title, "message": "Published" if "publish" not in url_after else "Unknown"}

            # Navigate back for next item
            try:
                await page.goto("https://www.goofish.com/publish", wait_until="domcontentloaded", timeout=15000)
            except Exception:
                pass
            logger.info(f"Publish done: {title[:30]} -> {result['message']}")
            return result
        except Exception as e:
            logger.error(f"Publish failed: {e}", exc_info=True)
            return {"success": False, "message": str(e)}

    async def _click_publish(self):
        for text in ["发布", "确认发布", "提交", "立即发布"]:
            for sel in [f"button:has-text('{text}')", f"[class*='btn']:has-text('{text}')", f".ant-btn:has-text('{text}')"]:
                try:
                    btn = self._page.locator(sel).first
                    if await btn.count() == 0:
                        continue
                    for _ in range(15):
                        is_dis = await btn.get_attribute("disabled")
                        cls = (await btn.get_attribute("class")) or ""
                        if not is_dis and "disabled" not in cls:
                            await btn.click()
                            return True
                        await asyncio.sleep(1)
                except Exception:
                    pass
        return False

    async def screenshot(self, path: str = "xianyu_debug.png") -> Optional[str]:
        if self._page:
            await self._page.screenshot(path=path, full_page=False)
            return path
        return None

    async def _cleanup(self):
        try:
            if self._context:
                await self._context.close()
            if self._playwright:
                await self._playwright.stop()
        except Exception:
            pass
        finally:
            self._ready = False
            self._logged_in = False
            self._page = None
            self._context = None
            self._playwright = None

    async def stop(self):
        await self._cleanup()
        logger.info("Xianyu stopped")

    @property
    def is_ready(self) -> bool:
        return self._ready

    @property
    def is_logged_in(self) -> bool:
        return self._logged_in


async def init_xianyu_publisher(screenshot_callback=None, refresh_callback=None) -> bool:
    global _publisher_instance
    try:
        if _publisher_instance is None:
            _publisher_instance = XianyuPublisherService()
        if not _publisher_instance.is_ready:
            await _publisher_instance.start(screenshot_callback=screenshot_callback, refresh_callback=refresh_callback)
        return True
    except Exception as e:
        logger.error(f"Xianyu init failed: {e}")
        _publisher_instance = None
        return False


async def shutdown_xianyu_publisher():
    global _publisher_instance
    if _publisher_instance:
        await _publisher_instance.stop()
        _publisher_instance = None


def get_xianyu_publisher() -> XianyuPublisherService:
    if not _publisher_instance or not _publisher_instance.is_ready:
        raise XianyuPublisherNotInitialized("Not initialized")
    return _publisher_instance
