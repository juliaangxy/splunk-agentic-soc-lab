#!/usr/bin/env bash
# Build the lab manual: packages the data app and the option-2 CloudFormation template from source into
# docs/downloads/ (never committed), then builds the HTML site. The GitHub Pages workflow runs this same script.
#
#   bash site/build.sh            -> site/build/  (open site/build/index.html, or: mkdocs serve -f site/mkdocs.yml)
#   MKDOCS=/path/to/mkdocs bash site/build.sh
set -euo pipefail
SITE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "${SITE}")"
DL="${SITE}/docs/downloads"
mkdir -p "${DL}"
tgz="$(bash "${ROOT}/data-app/build.sh")"
cp "${tgz}" "${DL}/soc_lab_genai.tgz"
python3 "${ROOT}/kb-stack/build.py" >/dev/null
cp "${ROOT}/kb-stack/dist/soclab-kb-stack.yaml" "${DL}/soclab-kb-stack.yaml"
"${MKDOCS:-mkdocs}" build --strict -f "${SITE}/mkdocs.yml" -d "${SITE}/build"
