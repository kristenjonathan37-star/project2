"""
Logging setup using Rich for colorful console output.
"""

import logging
from rich.logging import RichHandler
from rich.console import Console

console = Console()


def setup_logger(name: str = "crypto_bot", level: str = "INFO") -> logging.Logger:
    """Configure and return a logger with Rich handler."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=console, rich_tracebacks=True)],
    )
    return logging.getLogger(name)


logger = setup_logger()
