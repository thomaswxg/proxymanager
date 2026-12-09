import logging
import sys

from app.core.config import settings

SENSITIVE_KEYS = {"password", "token", "secret", "authorization", "uuid", "credential", "key"}


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = str(record.getMessage())
        lowered = msg.lower()
        if any(k in lowered for k in ("bearer ", "password=", "token=", "secret=")):
            record.msg = "[redacted log line]"
            record.args = ()
        return True


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    handler.addFilter(RedactFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO if settings.environment != "local" else logging.DEBUG)
