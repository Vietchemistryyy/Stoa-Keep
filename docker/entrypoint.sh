#!/bin/sh
# Chạy migration trước, rồi mới khởi động app (hoặc lệnh truyền vào container).
set -eu

echo "Chạy migration database..."
alembic upgrade head

exec "$@"
