import os
import random
import time

from flask import Flask, Response, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

app = Flask(__name__)

REQUESTS = Counter("http_requests_total", "Total HTTP requests", ["status"])
LATENCY = Histogram("http_request_duration_seconds", "Request latency in seconds")

# Fault switches, used to demonstrate a bad release
ERROR_RATE = float(os.getenv("ERROR_RATE", "0"))  # 0.5 = half the requests fail
LATENCY_MS = int(os.getenv("LATENCY_MS", "0"))    # extra delay per request
LEAK_KB = int(os.getenv("LEAK_KB", "0"))          # memory leaked per request
_leak = []


@app.before_request
def start_timer():
    request.start_time = time.time()


@app.after_request
def record_metrics(response):
    # Only count real traffic, not health checks or Prometheus scrapes
    if request.path == "/":
        REQUESTS.labels(status=str(response.status_code)).inc()
        LATENCY.observe(time.time() - request.start_time)
    return response


@app.route("/")
def home():
    if LATENCY_MS:
        time.sleep(LATENCY_MS / 1000)
    if LEAK_KB:
        _leak.append("x" * (LEAK_KB * 1024))
    if random.random() < ERROR_RATE:
        return jsonify(error="simulated failure"), 500
    return jsonify(message="Hello from the canary app",
                   version=os.getenv("APP_VERSION", "dev"))


@app.route("/health")
def health():
    return jsonify(status="ok")


@app.route("/metrics")
def metrics():
    return Response(generate_latest(), content_type=CONTENT_TYPE_LATEST)
