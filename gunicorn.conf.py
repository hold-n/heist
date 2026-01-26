"""Gunicorn configuration."""

import multiprocessing

bind = "0.0.0.0:8000"
workers = multiprocessing.cpu_count() * 2 + 1
worker_class = "sync"
timeout = 30
keepalive = 2
errorlog = "-"
accesslog = "-"
loglevel = "info"
