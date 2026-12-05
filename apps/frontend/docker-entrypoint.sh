#!/bin/sh
# Runs from /docker-entrypoint.d at nginx start: write the runtime config the GUI loads.
# GUI_API_BASE_URL empty (the default) means same origin, i.e. the /api proxy in nginx.conf.
set -eu
printf 'window.__APP_CONFIG__ = { apiBaseUrl: "%s" };\n' "${GUI_API_BASE_URL:-}" > /usr/share/nginx/html/config.js
