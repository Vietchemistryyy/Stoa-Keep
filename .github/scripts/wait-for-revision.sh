#!/usr/bin/env bash
# Đợi tới khi app chạy đúng bản vừa deploy. Dùng: wait-for-revision.sh <địa chỉ app> <commit>
# Phải so commit vì deploy hỏng thì Render vẫn giữ bản cũ, và /health của bản cũ vẫn báo ổn.
set -euo pipefail

deadline=$((SECONDS + ${WAIT_SECONDS:-900}))
while ((SECONDS < deadline)); do
  # Lúc khởi động, Render trả trang lỗi không phải JSON; coi như chưa sẵn sàng
  running=$(curl --silent --max-time 60 "$1/health" | jq --raw-output '.revision' 2>/dev/null || true)
  if [[ $running == "$2" ]]; then
    echo "$1 đang chạy $2."
    exit
  fi
  echo "Đang đợi, bản hiện tại: ${running:-chưa trả lời}"
  sleep "${POLL_SECONDS:-10}"
done
echo "::error::$1 không chạy được bản $2. Render vẫn giữ bản cũ; xem Logs của service trên Render." >&2
exit 1
