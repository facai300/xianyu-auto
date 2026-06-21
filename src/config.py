import os
import configparser
from src.logger import logger

def load_config(config_file: str = "") -> configparser.ConfigParser:
    if not config_file:
        config_file = os.environ.get("XIANYU_CONFIG", "config.conf")
    config = configparser.ConfigParser()
    try:
        config.read(config_file, encoding="utf-8")
    except Exception as e:
        logger.warning(f"Config error: {e}")

    if "Telegram" not in config:
        config["Telegram"] = {"bot_token": "", "channels": "", "auto_reply": "false"}
    if "Xianyu" not in config:
        config["Xianyu"] = {"phone": "15060525286", "headless": "false"}

    try:
        with open(config_file, "w", encoding="utf-8") as f:
            config.write(f)
    except Exception:
        pass
    return config

CONFIG = load_config()
