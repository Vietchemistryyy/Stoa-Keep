#!/usr/bin/env bash
# Đợi tới khi app chạy đúng bản vừa deploy. Dùng: wait-for-revision.sh <địa chỉ app> <commit>
# Phải so commit vì deploy hỏng thì Render vẫn giữ bản cũ, và /health của bản cũ vẫn báo ổn.
set -euo pipefail

deadline=$((SECONDS + ${WAIT_SECONDS:-900}))
while ((SECONDS < deadline)); do
  # Lúc khởi động, Render trả trang lỗi không phải JSON; coi như chưa sẵn sàng
  # `.revision` là cách trả lời của các bản cũ, cần khi rollback về một bản như vậy
  if curl --silent --max-time 60 "$1/health?revision=$2" |
    jq --exit-status --arg commit "$2" '.is_running_revision == true or .revision == $commit' >/dev/null 2>&1; then
    echo "$1 đang chạy $2."
    exit
  fi
  echo "Đang đợi, app chưa chạy bản này."
  sleep "${POLL_SECONDS:-10}"
done
echo "::error::$1 không chạy được bản $2. Render vẫn giữ bản cũ; xem Logs của service trên Render." >&2
exit 1
