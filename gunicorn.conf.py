"""
Gunicorn configuration for production deployment on Render.com
"""

import os

# Server socket binding
bind = f"0.0.0.0:{os.environ.get('PORT', '10000')}"

# Number of worker processes (2-4 x num CPU cores)
workers = int(os.environ.get('WEB_CONCURRENCY', 4))

# Worker class
worker_class = 'sync'

# Timeout for worker processes (seconds)
timeout = 120

# Keep-alive connections (seconds)
keepalive = 5

# Maximum number of pending connections
backlog = 2048

# Logging
accesslog = '-'
errorlog = '-'
loglevel = 'info'

# Process naming
proc_name = 'file-dropzone'

# Server mechanics
daemon = False
pidfile = None

# SSL (handled by Render's load balancer)
forwarded_allow_ips = '*'
secure_scheme_headers = {
    'X-FORWARDED-PROTOCOL': 'ssl',
    'X-FORWARDED-PROTO': 'https',
    'X-FORWARDED-SSL': 'on'
}
