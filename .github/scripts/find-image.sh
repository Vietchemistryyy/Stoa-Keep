#!/usr/bin/env bash
# In ra commit có image cần deploy cho một phiên bản. Dùng: find-image.sh <phiên bản>
# Image nằm ở $IMAGE:sha-<commit>. Phiên bản là một trong các dạng:
#   sha-<commit>   đúng image của commit đó
#   vX.Y.Z-rc.N    image của commit được gắn tag
#   vX.Y.0         image của bản rc mới nhất, vì production chỉ chạy image đã thử ở staging (ADR-0002)
#   vX.Y.Z (Z > 0) bản vá gấp: image của chính commit đó, không qua rc
set -euo pipefail

version=$1

fail() {
  echo "::error::$1" >&2
  exit 1
}

has_image() {
  docker buildx imagetools inspect "$IMAGE:$1" >/dev/null 2>&1
}

# Khác biệt giữa hai commit, không tính tài liệu. Khớp với `paths` trong ci.yml: file .md trong src/ là
# prompt của AI nên vẫn tính.
app_changes() {
  git diff --unified=0 "$@" -- . ':!docs' ':!*.md' ':!.release-please-manifest.json'
  git diff --unified=0 "$@" -- 'src/*.md'
}

if [[ $version == sha-* ]]; then
  has_image "$version" || fail "Không có image $version."
  echo "${version#sha-}"
  exit
fi

# Bản này đã từng chạy ổn (deploy xong mới có tag): dùng lại đúng image đó, là trường hợp rollback
if has_image "$version"; then
  docker buildx imagetools inspect "$IMAGE:$version" \
    --format '{{index .Image.Config.Labels "org.opencontainers.image.revision"}}'
  exit
fi

git rev-parse --quiet --verify "refs/tags/$version" >/dev/null || fail "Không có tag $version."

source_tag=$version
if [[ $version =~ ^v[0-9]+\.[0-9]+\.0$ ]]; then
  source_tag=$(git tag --list "$version-rc.*" --sort=-version:refname | head -n 1)
  [[ -n $source_tag ]] || fail "$version chưa có bản rc nào. Gắn tag $version-rc.1 và thử trên staging trước."
  # release-please chỉ thêm CHANGELOG và đổi số phiên bản. Khác hơn thế là có code chưa qua staging.
  [[ -z $(app_changes -I'^(__)?version(__)? = "' "$source_tag" "$version") ]] || fail "$version có code chưa thử trong $source_tag. Gắn tag rc mới, thử trên staging rồi chạy lại."
fi

# CI không build image cho commit chỉ sửa tài liệu, nên lùi về commit gần nhất có image
source_commit=$(git rev-parse "$source_tag^{commit}")
for commit in $(git rev-list --first-parent --max-count=30 "$source_commit"); do
  [[ -z $(app_changes "$commit" "$source_commit") ]] ||
    fail "$source_tag chưa có image. CI của commit đó đang chạy hoặc bị lỗi."
  if has_image "sha-$commit"; then
    echo "$commit"
    exit
  fi
done
fail "Không tìm thấy image cho $source_tag."
