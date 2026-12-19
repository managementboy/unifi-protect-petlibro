#!/bin/bash
# Run in a disposable checkout on a GitHub-hosted runner.
set -euo pipefail
pin=$(sed -n 's/^revision=//p' build.sh)
target=${1:-$pin}
[[ $pin =~ ^[0-9a-f]{40}$ && $target =~ ^[0-9a-f]{40}$ ]] || exit 1
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
source_dir="$scratch/source"
git clone --quiet --no-checkout --single-branch --branch petlibro \
  https://github.com/tannerln7/go2rtc.git "$source_dir"
git -C "$source_dir" merge-base --is-ancestor "$pin" "$target"
git -C "$source_dir" merge-base --is-ancestor "$target" HEAD
for file in LICENSE LICENSE-petlibro-local; do
  git -C "$source_dir" show "$target:$file"
done >"$scratch/notices"
cmp THIRD_PARTY_NOTICES "$scratch/notices"

mkdir "$scratch/project"
cp -R build.sh patches "$scratch/project/"
cd "$scratch/project"
if [[ $pin != "$target" ]]; then
  # Only refresh the pin and the literal app version. A real conflict must fail.
  version=$(git -C "$source_dir" show "$target:main.go" |
    sed -nE 's/^[[:space:]]*app\.Version = "([0-9]+\.[0-9]+\.[0-9]+)"$/\1/p')
  [[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 1
  sed -i "s/^revision=$pin$/revision=$target/" build.sh
  sed -i -E "s/^([-+][[:space:]]*app\\.Version = )\"[0-9.]+\"$/\\1\"$version\"/" patches/read-only-camera.patch
fi
./build.sh "$source_dir" "$scratch/translator"
govulncheck -mode=binary "$scratch/translator"
