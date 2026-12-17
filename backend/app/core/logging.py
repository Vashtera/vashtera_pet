"""Application-wide logging configuration.

Call :func:`setup_logging` exactly once, at application startup (for example
in ``main.py``, before the FastAPI app is created). After that, every module
only needs to obtain its own logger and write to it::

    import logging

    logger = logging.getLogger(__name__)
    logger.info("Booking created: booking_id=%s", booking_id)

Modules never create handlers or formatters themselves. All records
propagate to the root logger configured here, which sends them to the
console and, optionally, to a rotating log file.

Console output is always enabled — this is what Docker collects
(``docker compose logs``).

The file handler is enabled only when ``LOG_TO_FILE=true`` is set in
``.env`` (or the environment). Use it locally; inside Docker logs should
stay on stdout/stderr.
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.core.config import settings  # pydantic-settings, has log_to_file: bool

LOG_DIR = Path("logs")
LOG_FILE = LOG_DIR / "vashtera.log"


def setup_logging(level: str = "INFO") -> None:
    """Configure application-wide logging: console plus optional file.

    Every log record is always written to the console (the terminal where
    the server is running).

    Additionally, if ``settings.log_to_file`` is ``True``, records are
    written to the file ``logs/vashtera.log``. When it reaches 5 MB it is
    renamed to ``vashtera.log.1`` and a fresh file is started. Up to 3
    archived files are kept, the oldest one is deleted. This prevents the
    log from growing without limit.

    Each line has the same format in both places::

      2026-11-10 13:20:01 | INFO     | app.services.bookings_service | Booking cancelled

    that is: time | level | name of the module that wrote it | message.

    The ``logs/`` directory is created automatically if the file handler
    is enabled and the directory does not exist.

    Note:
        This function configures the *root* logger, so it affects every
        logger in the application, including those of third-party
        libraries. It should be called only once. ``logging.basicConfig``
        does nothing if the root logger already has handlers, so a second
        call will silently be ignored.

    Args:
        level: Minimum severity that will be recorded. Records below this
            level are discarded. One of ``"DEBUG"``, ``"INFO"``,
            ``"WARNING"``, ``"ERROR"``, ``"CRITICAL"``. Use ``"INFO"`` in
            normal operation and ``"DEBUG"`` only while investigating a
            problem. Ideally the value comes from the settings (``.env``)
            so it can be changed without editing code.

    Raises:
        ValueError: If ``level`` is not a valid logging level name.
    """
    # The template that defines how every log line looks.
    # %(levelname)-8s pads the level name to 8 characters so that columns
    # line up (INFO and WARNING start the next column at the same position).
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    )

    handlers: list[logging.Handler] = []

    # Handler no. 1: console (stderr by default). Always enabled.
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    handlers.append(console_handler)

    # Handler no. 2: rotating file. Enabled only when LOG_TO_FILE=true.
    # Inside Docker this should stay disabled — stdout/stderr is the way.
    if settings.log_to_file:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            LOG_FILE,
            maxBytes=5_000_000,  # rotate at about 5 MB
            backupCount=3,  # keep 3 archives (.log.1, .log.2, .log.3)
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        handlers.append(file_handler)

    # Connect everything to the root logger: set the minimum level and
    # attach the handlers. From now on any logger obtained via
    # logging.getLogger(__name__) passes its records here.
    logging.basicConfig(level=level, handlers=handlers)
