"""Application logging configuration."""

import logging


def configure_logging(log_level: str) -> None:
    """Configure consistent log output for the application."""
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True,
    )
