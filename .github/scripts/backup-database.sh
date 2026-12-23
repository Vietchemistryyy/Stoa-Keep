#!/usr/bin/env bash
# Sao lưu database production ra object storage (bất kỳ nơi nào nói được S3, ví dụ Backblaze B2).
# Dùng: backup-database.sh <thư mục trong bucket>
#
# Không lưu bằng artifact của GitHub: repo này public nên ai đăng nhập GitHub cũng tải artifact được, mà
# trong bản sao lưu có nhật ký và chi tiêu.
set -euo pipefail

for variable in DATABASE_URL BACKUP_BUCKET BACKUP_ENDPOINT AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY; do
  if [[ -z ${!variable:-} ]]; then
    echo "::error::Chưa đặt $variable cho việc sao lưu, xem docs/runbook.md." >&2
    exit 1
  fi
done

file="stoa-keep-$(date --utc +%Y-%m-%dT%H-%M-%SZ).dump"
directory=$(mktemp -d)
trap 'rm -rf "$directory"' EXIT

# Dùng pg_dump trong image cùng phiên bản với database; bản cài sẵn trên máy của GitHub cũ hơn và từ chối
# chạy. Chuỗi kết nối đi qua biến môi trường để không hiện trong danh sách tiến trình.
postgres() { docker run --rm --interactive --network host --env DATABASE_URL postgres:17 "$@"; }

# shellcheck disable=SC2016 # biến được mở ra bên trong container
postgres sh -c 'pg_dump --format=custom --no-owner --no-acl --dbname="$DATABASE_URL"' >"$directory/$file"
# File hỏng hoặc thiếu bảng user thì dừng ở đây, không để tới lúc cần khôi phục mới biết
contents=$(postgres pg_restore --list <"$directory/$file")
if [[ $contents != *"TABLE DATA public user "* ]]; then
  echo "::error::Bản sao lưu không có bảng user, có thể chuỗi kết nối trỏ nhầm database." >&2
  exit 1
fi

# Nhiều nơi lưu tương thích S3 chưa nhận kiểu checksum mới mà AWS CLI bật sẵn
export AWS_REQUEST_CHECKSUM_CALCULATION=when_required AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-us-east-1}
aws s3 cp --only-show-errors --endpoint-url "$BACKUP_ENDPOINT" \
  "$directory/$file" "s3://$BACKUP_BUCKET/$1/$file"
echo "Đã lưu $1/$file ($(stat --format=%s "$directory/$file") byte)."
