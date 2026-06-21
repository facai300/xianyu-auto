import asyncio, json, os, httpx, re
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from src.logger import logger
from src.services.xianyu_publisher import (
    get_xianyu_publisher, XianyuPublisherNotInitialized,
    init_xianyu_publisher, shutdown_xianyu_publisher,
)
from src.services.telegram_monitor import get_telegram_monitor, TelegramMonitorNotInitializedError
from src.config import CONFIG
from src.schemas.xianyu import XianyuPublishRequest, XianyuStatusResponse

router = APIRouter(prefix="/xianyu", tags=["Xianyu"])
TELEGRAM_CHAT_ID = -1003931331810
BOT_TOKEN = CONFIG.get("Telegram", "bot_token", fallback="")
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GEN_IMAGES_DIR = os.path.join(PROJECT_ROOT, "gen_images")
WEBAI_URL = "http://localhost:6969"
_publish_sessions: dict = {}


async def _notify_tg(text: str):
    if not BOT_TOKEN:
        return
    try:
        async with httpx.AsyncClient() as c:
            await c.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                         json={"chat_id": TELEGRAM_CHAT_ID, "text": text})
    except Exception:
        pass


async def _call_webai(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=60) as c:
        resp = await c.post(f"{WEBAI_URL}/gemini",
                            json={"message": prompt, "model": "gemini-3-pro"})
        resp.raise_for_status()
        return resp.json().get("response", "")


async def _download_tg_image(file_id: str, fname: str | None = None) -> str | None:
    if not BOT_TOKEN:
        return None
    os.makedirs(GEN_IMAGES_DIR, exist_ok=True)
    async with httpx.AsyncClient() as c:
        resp = await c.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getFile?file_id={file_id}")
        data = resp.json()
        if not data.get("ok"):
            return None
        fp = data["result"]["file_path"]
        dl = await c.get(f"https://api.telegram.org/file/bot{BOT_TOKEN}/{fp}")
        ext = fp.split(".")[-1] if "." in fp else "jpg"
        save = os.path.join(GEN_IMAGES_DIR, fname or f"tg_{file_id[-8:]}.{ext}")
        with open(save, "wb") as f:
            f.write(dl.content)
        return save


async def _generate_images(title: str, desc: str) -> list[str]:
    """Generate product images via external WebAI /gemini-images endpoint."""
    paths = []
    try:
        prompt = f"请生成一张商品展示图，用于闲鱼发布。商品：{title}。描述：{desc[:100]}。白色背景，产品清晰展示。"
        async with httpx.AsyncClient(timeout=120) as c:
            resp = await c.post(f"{WEBAI_URL}/gemini-images",
                                json={"message": prompt, "model": "gemini-3-pro"})
            if resp.status_code == 200:
                data = resp.json()
                paths = data.get("images", [])
                logger.info(f"Generated {len(paths)} images via WebAI")
    except Exception as e:
        logger.warning(f"Image gen failed: {e}")
    return paths


async def _do_publish(user_desc: str, user_images: list[str] | None = None):
    user_images = user_images or []
    try:
        publisher = get_xianyu_publisher()
        if not publisher.is_logged_in:
            await _notify_tg("❌ 闲鱼未登录")
            return

        await _notify_tg("🤖 AI 正在生成商品信息...")
        info_prompt = (
            "你是一个闲鱼商品发布助手。根据描述，生成完整商品信息。"
            '请严格按JSON返回：{"title":"标题(20字内)","price":"价格(数字)","description":"描述(50-200字)"}\n\n'
            f"描述：{user_desc}"
        )
        ai_text = await _call_webai(info_prompt)
        ai_text = ai_text.split("```")[1] if "```" in ai_text else ai_text
        if ai_text.startswith("json"):
            ai_text = ai_text[4:]
        item_data = json.loads(ai_text.strip())

        image_paths = list(user_images)
        if not image_paths:
            try:
                image_paths = await _generate_images(item_data.get("title", ""), item_data.get("description", ""))
            except Exception as e:
                logger.warning(f"Image gen skipped: {e}")

        await _notify_tg(f"📦 准备发布：{item_data.get('title','')} ¥{item_data.get('price','')} 图片:{len(image_paths)}张")
        item_data["images"] = image_paths
        result = await publisher.publish_item(item_data)
        await _notify_tg("✅ 发布成功！" if result.get("success") else f"❌ 失败：{result.get('message','')}")
    except json.JSONDecodeError as e:
        await _notify_tg(f"❌ AI 解析失败：{e}")
    except Exception as e:
        await _notify_tg(f"❌ 错误：{str(e)[:100]}")


async def _handle_publish_command(text: str, msg_data: dict):
    chat_id = msg_data.get("chat_id", 0)
    if text.strip() == "结束":
        session = _publish_sessions.pop(chat_id, None)
        if not session:
            await _notify_tg("⚠️ 没有积累的内容")
            return
        await _do_publish(session.get("text", ""), session.get("images", []))
        return
    if text.strip() == "发布":
        _publish_sessions[chat_id] = {"text": "", "images": []}
        await _notify_tg("📝 开始积累，发文字和图片均可，最后发「结束」来发布")
        return
    if chat_id in _publish_sessions:
        s = _publish_sessions[chat_id]
        if text:
            s["text"] += text + "\n"
        if msg_data.get("has_media") and msg_data.get("file_id"):
            p = await _download_tg_image(msg_data["file_id"])
            if p:
                s["images"].append(p)
        await _notify_tg(f"✅ 已积累 {len(s['text'])}字 {len(s['images'])}图")
        return
    user_desc = text[len("发布"):].strip() if text.startswith("发布") else ""
    if user_desc:
        await _do_publish(user_desc, [])


def _get_publisher():
    try:
        return get_xianyu_publisher()
    except XianyuPublisherNotInitialized as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/status", response_model=XianyuStatusResponse)
async def get_status():
    try:
        p = get_xianyu_publisher()
        return XianyuStatusResponse(logged_in=p.is_logged_in, browser_ready=p.is_ready)
    except XianyuPublisherNotInitialized:
        return XianyuStatusResponse()


@router.post("/start")
async def start_publisher():
    async def _send_screenshot(path_or_msg: str):
        if not BOT_TOKEN:
            return
        async with httpx.AsyncClient() as c:
            if path_or_msg == "LOGIN_SUCCESS":
                await c.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                             json={"chat_id": TELEGRAM_CHAT_ID, "text": "✅ 闲鱼登录成功！"})
                return
            try:
                with open(path_or_msg, "rb") as f:
                    await c.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
                                 data={"chat_id": TELEGRAM_CHAT_ID, "caption": "请扫码登录"},
                                 files={"photo": f})
            except Exception:
                pass

    success = await init_xianyu_publisher(screenshot_callback=_send_screenshot, refresh_callback=_send_screenshot)
    if not success:
        raise HTTPException(status_code=500, detail="Start failed")

    try:
        tg = get_telegram_monitor()
        tg.set_publish_handler(_handle_publish_command)
    except TelegramMonitorNotInitializedError:
        pass

    p = get_xianyu_publisher()
    return {"message": "Xianyu started", "logged_in": p.is_logged_in}


@router.post("/stop")
async def stop_publisher():
    await shutdown_xianyu_publisher()
    return {"message": "Stopped"}


@router.post("/publish")
async def publish_item(request: XianyuPublishRequest):
    publisher = _get_publisher()
    result = await publisher.publish_item(request.model_dump())
    if not result.get("success"):
        raise HTTPException(status_code=500, detail=result.get("message", "Failed"))
    return result


@router.get("/screenshot")
async def take_screenshot():
    publisher = _get_publisher()
    path = await publisher.screenshot()
    if path:
        return FileResponse(path, media_type="image/png")
    raise HTTPException(status_code=500, detail="Failed")
