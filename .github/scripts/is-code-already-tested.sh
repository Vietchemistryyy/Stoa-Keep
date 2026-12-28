#!/usr/bin/env bash
# In ra true nếu job test của một PR đã chạy xanh với code giống hệt commit đang đứng, ngược lại in false.
# Dùng: is-code-already-tested.sh <owner/repo>
# So bằng mã cây thư mục (tree) của git: chỉ cần một file khác nhau, kể cả workflow này, là mã khác nhau.
set -euo pipefail

tree=$(git rev-parse "HEAD^{tree}")
# Chỉ tin PR từ nhánh của chính repo này: PR từ fork sửa được workflow để tự nhận là đã test.
# Không hỏi được GitHub thì coi như chưa test, để CI chạy đủ thay vì đỏ
if ! tested=$(gh api "repos/$1/actions/artifacts?name=tested-tree-$tree&per_page=100" --jq '
  [.artifacts[] | select(.expired | not) | .workflow_run
   | select(.head_repository_id != null and .head_repository_id == .repository_id)] | length > 0'); then
  tested=false
fi
echo "$tested"
