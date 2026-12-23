#!/usr/bin/env bash
# Package the lab's data app from source (never commit the package): data-app/dist/soc_lab_genai-<version>.tgz
# Participants install it with Apps > Manage Apps > Install app from file.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VER="$(sed -n 's/^version *= *//p' "${HERE}/soc_lab_genai/default/app.conf")"
mkdir -p "${HERE}/dist"
OUT="${HERE}/dist/soc_lab_genai-${VER}.tgz"
COPYFILE_DISABLE=1 tar --no-xattrs -czf "${OUT}" -C "${HERE}" --exclude '__pycache__' --exclude '.DS_Store' --exclude 'local' soc_lab_genai
echo "${OUT}"
