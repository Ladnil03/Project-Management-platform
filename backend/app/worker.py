from celery import Celery

from app.config import Settings

worker = Celery("pm", broker=Settings().redis_url.get_secret_value())
worker.conf.update(
    accept_content=["json"],
    task_serializer="json",
    broker_connection_retry_on_startup=True,
)
