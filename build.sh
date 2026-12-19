#!/bin/bash
# Build from a pinned Git object in a private, disposable directory.
set -euo pipefail
umask 077
revision=731865bb192c0d166db190929d732f8a63a98ea8
here=$(cd "$(dirname "$0")" && pwd)
upstream=${1:?Usage: ./build.sh /path/to/go2rtc /new/path/to/translator}
out=${2:?Specify an unused output path}
[[ ! -e $out && ! -L $out ]] || { echo 'Output already exists' >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export GOFLAGS="" GOTOOLCHAIN=local GIT_NO_REPLACE_OBJECTS=1 GOWORK=off CGO_ENABLED=0
git -C "$upstream" archive --format=tar "$revision" | tar -xf - -C "$tmp"
(
  cd "$tmp"
  for patch in disable-exec-ffmpeg restrict-peers fixed-snapshot ws-discovery read-only-camera; do
    git apply --whitespace=error "$here/patches/$patch.patch"
  done
  go test -mod=readonly ./internal/bridgepeer ./internal/bridgejpeg ./internal/bridgewsd ./internal/onvif
  GOOS=linux GOARCH=arm64 go build -mod=readonly -buildvcs=false -trimpath -o translator .
)
( set -C; cat "$tmp/translator" >"$out" )
chmod 700 "$out"
sha256sum "$out"
