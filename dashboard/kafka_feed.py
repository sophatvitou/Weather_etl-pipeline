"""Background Kafka consumer thread for the Streamlit dashboard."""
from collections import deque
from datetime import datetime, timezone
import json
import logging
import os
import threading
import time

from confluent_kafka import Consumer, KafkaError, KafkaException

log = logging.getLogger("dashboard.kafka")


class KafkaFeed:
    """Single background consumer pushing `weather.cleaned` records into a bounded deque."""

    def __init__(self, maxlen: int = 500) -> None:
        self.bootstrap_servers = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
        self.topic = os.getenv("KAFKA_TOPIC", "weather.cleaned")
        self.group_id = os.getenv("KAFKA_GROUP_ID", "weather-dashboard-streamlit")
        self.messages: deque[dict] = deque(maxlen=maxlen)

        self._lock = threading.Lock()
        self._connected = False
        self._last_error: str | None = "Connecting to broker..."
        self._last_message_at: datetime | None = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop, name="kafka-weather-consumer", daemon=True
            )
            self._thread.start()

    def status(self) -> dict:
        with self._lock:
            return {
                "connected": self._connected,
                "last_error": self._last_error,
                "last_message_at": self._last_message_at,
                "buffered_count": len(self.messages),
            }

    def snapshot(self) -> list[dict]:
        # deque iteration Copy is atomic enough under GIL, but lock keeps it consistent.
        with self._lock:
            return list(self.messages)

    def _set_state(self, connected: bool, error: str | None = None) -> None:
        with self._lock:
            self._connected = connected
            self._last_error = error

    def _on_error(self, err: KafkaError) -> None:
        log.warning("Kafka client error callback: %s", err)
        self._set_state(False, str(err))

    def _run_loop(self) -> None:
        backoff = 1.0
        while not self._stop_event.is_set():
            consumer: Consumer | None = None
            try:
                consumer = Consumer({
                    "bootstrap.servers": self.bootstrap_servers,
                    "group.id": self.group_id,
                    "auto.offset.reset": "latest",
                    "enable.auto.commit": True,
                    "session.timeout.ms": 10000,
                    "socket.timeout.ms": 5000,
                    "error_cb": self._on_error,
                })
                # Probe broker + topic metadata so we know immediately if Kafka is reachable.
                md = consumer.list_topics(topic=self.topic, timeout=5.0)
                topic_md = md.topics.get(self.topic)
                if topic_md is None or topic_md.error is not None:
                    raise KafkaException(
                        topic_md.error if topic_md and topic_md.error else f"Topic {self.topic} not found"
                    )

                consumer.subscribe([self.topic])
                self._set_state(True, None)
                backoff = 1.0
                last_probe = time.monotonic()
                log.info("Subscribed to Kafka topic %s (group=%s)", self.topic, self.group_id)

                while not self._stop_event.is_set():
                    msg = consumer.poll(1.0)
                    now_mono = time.monotonic()
                    if msg is None:
                        # Periodically verify broker reachability when idle
                        if now_mono - last_probe >= 10.0:
                            last_probe = now_mono
                            consumer.list_topics(topic=self.topic, timeout=3.0)
                            self._set_state(True, None)
                        continue

                    if msg.error():
                        if msg.error().code() == KafkaError._PARTITION_EOF:
                            continue
                        self._set_state(False, str(msg.error()))
                        continue

                    try:
                        payload = json.loads(msg.value().decode("utf-8"))
                    except (UnicodeDecodeError, ValueError, TypeError) as exc:
                        log.warning("Skipping malformed Kafka message: %s", exc)
                        continue

                    with self._lock:
                        self.messages.append(payload)
                        self._last_message_at = datetime.now(timezone.utc)
                        self._connected = True
                        self._last_error = None
                    last_probe = now_mono

            except Exception as exc:
                self._set_state(False, f"Broker unavailable ({exc})")
                log.warning("Kafka consumer error (retrying in %.1fs): %s", backoff, exc)
                self._stop_event.wait(backoff)
                backoff = min(backoff * 2.0, 30.0)
            finally:
                if consumer is not None:
                    try:
                        consumer.close()
                    except Exception:
                        pass
