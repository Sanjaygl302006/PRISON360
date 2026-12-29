"""Structured application logging using stdlib logging + structlog when available."""

import logging
import sys

try:
    import structlog

    def configure_logging(debug: bool = True) -> None:
        level = logging.DEBUG if debug else logging.INFO
        logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level)
        structlog.configure(
            processors=[
                structlog.contextvars.merge_contextvars,
                structlog.processors.add_log_level,
                structlog.processors.TimeStamper(fmt="iso"),
                structlog.dev.ConsoleRenderer() if debug else structlog.processors.JSONRenderer(),
            ],
            wrapper_class=structlog.make_filtering_bound_logger(level),
            cache_logger_on_first_use=True,
        )

    def get_logger(name: str = "prison360"):
        return structlog.get_logger(name)

except ImportError:

    class _StdlibStructuredLogger:
        """Minimal wrapper so stdlib logging accepts structlog-style **kwargs."""

        def __init__(self, logger: logging.Logger) -> None:
            self._logger = logger

        def _fmt(self, msg: object, kwargs: dict) -> str:
            if not kwargs:
                return str(msg)
            extras = " ".join(f"{k}={v!r}" for k, v in kwargs.items())
            return f"{msg} {extras}"

        def debug(self, msg: object, *args: object, **kwargs: object) -> None:
            self._logger.debug(self._fmt(msg, kwargs), *args)

        def info(self, msg: object, *args: object, **kwargs: object) -> None:
            self._logger.info(self._fmt(msg, kwargs), *args)

        def warning(self, msg: object, *args: object, **kwargs: object) -> None:
            self._logger.warning(self._fmt(msg, kwargs), *args)

        def error(self, msg: object, *args: object, **kwargs: object) -> None:
            self._logger.error(self._fmt(msg, kwargs), *args)

        def exception(self, msg: object, *args: object, **kwargs: object) -> None:
            self._logger.exception(self._fmt(msg, kwargs), *args)

        def critical(self, msg: object, *args: object, **kwargs: object) -> None:
            self._logger.critical(self._fmt(msg, kwargs), *args)

    def configure_logging(debug: bool = True) -> None:
        level = logging.DEBUG if debug else logging.INFO
        logging.basicConfig(
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            stream=sys.stdout,
            level=level,
        )

    def get_logger(name: str = "prison360"):
        return _StdlibStructuredLogger(logging.getLogger(name))

