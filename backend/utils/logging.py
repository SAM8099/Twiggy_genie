import logging
import os
import sys

class RelativePathFilter(logging.Filter):
    def __init__(self, base_dir):
        super().__init__()
        self.base_dir = base_dir

    def filter(self, record):
        rel_path = os.path.relpath(record.pathname, self.base_dir)
        record.relpath = rel_path.replace(os.sep, '/')
        return True

def setup_logger():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    logger = logging.getLogger("terminal_logger")
    logger.setLevel(logging.INFO)
    if logger.hasHandlers():
        logger.handlers.clear()
    terminal_handler = logging.StreamHandler(sys.stdout)
    log_format = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(relpath)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    terminal_handler.setFormatter(log_format)
    logger.addHandler(terminal_handler)
    logger.addFilter(RelativePathFilter(base_dir))
    return logger
