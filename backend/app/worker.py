import ssl

from celery import Celery

from app.config import Settings

_redis_url = Settings().redis_url.get_secret_value()
_ssl_opts = (
    {"ssl_cert_reqs": ssl.CERT_REQUIRED} if _redis_url.startswith("rediss://") else None
)

worker = Celery(
    "pm",
    broker=_redis_url,
    include=["app.modules.ai.tasks"],
)
worker.conf.update(
    task_default_queue="ai",
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_ignore_result=True,
    broker_transport_options={"socket_timeout": 10, "socket_connect_timeout": 5},
    accept_content=["json"],
    task_serializer="json",
    broker_connection_retry_on_startup=True,
    broker_use_ssl=_ssl_opts,
)
