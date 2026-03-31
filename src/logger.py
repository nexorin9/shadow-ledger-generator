# shadow-ledger-generator/src/logger.py
"""日志工具模块"""

import logging
import os
from typing import Optional


def setup_logger(
    level: str = "INFO",
    output_path: Optional[str] = None,
    module_name: str = "shadow_ledger"
) -> logging.Logger:
    """
    设置并返回日志记录器

    Args:
        level: 日志级别，支持 DEBUG/INFO/WARNING/ERROR
        output_path: 日志输出路径，默认为 logs/shadow_ledger.log
        module_name: 日志记录器名称

    Returns:
        配置好的 logger 实例
    """
    # 将字符串级别转换为 logging 常量
    level_map = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
    }
    log_level = level_map.get(level.upper(), logging.INFO)

    # 创建 logger
    logger = logging.getLogger(module_name)
    logger.setLevel(log_level)

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    # 设置日志格式
    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # 控制台输出 handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 文件输出 handler
    if output_path is None:
        # 默认输出到 logs/shadow_ledger.log
        log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
        os.makedirs(log_dir, exist_ok=True)
        output_path = os.path.join(log_dir, "shadow_ledger.log")

    # 确保输出目录存在
    log_dir = os.path.dirname(output_path)
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)

    file_handler = logging.FileHandler(output_path, mode="a", encoding="utf-8")
    file_handler.setLevel(log_level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


def get_logger(name: str = "shadow_ledger") -> logging.Logger:
    """
    获取已配置的日志记录器

    Args:
        name: 日志记录器名称

    Returns:
        日志记录器实例
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        # 如果还没有配置，使用默认设置
        return setup_logger()
    return logger
