"""Gunicorn configuration."""

import multiprocessing
from pathlib import Path

# Server
bind = "0.0.0.0:8000"
workers = multiprocessing.cpu_count() * 2 + 1
worker_class = "sync"
timeout = 30
keepalive = 2

# Logging
log_dir = Path(__file__).parent / "logs"
log_dir.mkdir(exist_ok=True)

errorlog = str(log_dir / "error.log")
accesslog = str(log_dir / "access.log")
loglevel = "info"
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)s'
