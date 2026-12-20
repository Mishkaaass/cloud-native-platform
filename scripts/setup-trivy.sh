#!/usr/bin/env bash
# CI-only installation from pinned upstream release and reviewed checksum list.
set -euo pipefail
version=0.77.0
checksum=8bae635124385ea8e63dfbf5308ea30df8de6326a01be38368360b67de65977a
[[ "$(uname -m)" = x86_64 && "${GITHUB_ACTIONS:-}" == true ]]
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
base="https://github.com/aquasecurity/trivy/releases/download/v$version"
archive="trivy_${version}_Linux-64bit.tar.gz"
list="trivy_${version}_checksums.txt"
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-time 180 "$base/$list" -o "$list"
printf '%s  %s\n' "$checksum" "$list" | sha256sum -c -
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-time 300 "$base/$archive" -o "$archive"
awk -v n="$archive" '$2==n { print; count++ } END { if(count!=1) exit 1 }' "$list" > expected.sha256
sha256sum -c expected.sha256
mkdir -p "$RUNNER_TEMP/cloud-native-tools"
tar -xzf "$archive" trivy
install -m 0755 trivy "$RUNNER_TEMP/cloud-native-tools/trivy"
echo "$RUNNER_TEMP/cloud-native-tools" >> "$GITHUB_PATH"
