#!/bin/bash
# Adds to the GraalVM in $JAVA_HOME what Hydra needs and setup.sh does not install:
#   1. the languages Python, JavaScript and LLVM ("gu install python js llvm" fails: it cannot read Oracle's list);
#   2. with --venv, only needed to build Hydra's image: hydra-venv, the Python packages of that image, built in a
#      Debian 12 container (numpy 1.23.5 does not compile with the newer compiler of argo-builder).
# Run it once, after setup.sh: source env.sh && bash benchmarks/traces/prepare-graalvm.sh [--venv]
set -euo pipefail

VERSION=23.0.0
CE=https://github.com/graalvm/graalvm-ce-builds/releases/download/graal-$VERSION
SUFFIX=java17-linux-amd64-$VERSION.jar
# In this order: each one needs the ones before it.
COMPONENTS=(
    "$CE/icu4j-installable-ce-$SUFFIX"
    "$CE/regex-installable-ce-$SUFFIX"
    "$CE/llvm-toolchain-installable-$SUFFIX"
    "$CE/llvm-installable-svm-$SUFFIX"
    "https://github.com/oracle/graaljs/releases/download/graal-$VERSION/js-installable-svm-$SUFFIX"
    "https://github.com/oracle/graalpython/releases/download/graal-$VERSION/python-installable-svm-$SUFFIX"
)
PACKAGES="requests==2.22.0 urllib3==1.25.11 pillow==9.2.0 igraph==1.0.0 numpy==1.23.5"

[[ -x "${JAVA_HOME:-}/bin/gu" ]] || { echo "JAVA_HOME is not a GraalVM. Run: source env.sh" >&2; exit 1; }
grep -q "GRAALVM_VERSION=\"$VERSION\"" "$JAVA_HOME/release" || { echo "JAVA_HOME is not GraalVM $VERSION." >&2; exit 1; }

DOWNLOADS="$(mktemp -d "$JAVA_HOME/downloads.XXXXXX")"
trap 'rm -rf "${DOWNLOADS:?}"' EXIT

for url in "${COMPONENTS[@]}"; do
    file="$(basename "$url")"
    name="${file%%-installable*}"
    if [[ -f "$JAVA_HOME/lib/installer/components/org.graalvm.$name.component" ]]; then
        echo "$name: already installed"
        continue
    fi
    curl -fsSL -o "$DOWNLOADS/$file" "$url"
    curl -fsSL -o "$DOWNLOADS/$file.sha256" "$url.sha256"
    echo "$(cut -d' ' -f1 "$DOWNLOADS/$file.sha256")  $DOWNLOADS/$file" | sha256sum --check --quiet
    "$JAVA_HOME/bin/gu" install --non-interactive -L "$DOWNLOADS/$file" < /dev/null > "$DOWNLOADS/gu.log" 2>&1 \
        || { cat "$DOWNLOADS/gu.log" >&2; exit 1; }
    echo "$name: installed"
done

if [[ "${1:-}" != "--venv" ]]; then
    exit 0
fi

if [[ -d "$JAVA_HOME/hydra-venv" ]]; then
    echo "hydra-venv: already exists"
else
    echo "hydra-venv: building $PACKAGES"
    # The same path inside the container, because the environment stores it. As root for apt; the files are given
    # back to you at the end.
    docker run --rm -e JAVA_HOME="$JAVA_HOME" -e PACKAGES="$PACKAGES" -e OWNER="$(id -u):$(id -g)" \
        -e NPY_NUM_BUILD_JOBS=16 -v "$JAVA_HOME:$JAVA_HOME" debian:12 bash -euc '
            venv="$JAVA_HOME/hydra-venv"
            trap "rm -rf \"$venv\"" ERR
            trap "chown -R $OWNER \"$JAVA_HOME\"" EXIT
            apt-get update -qq
            apt-get install -y -qq build-essential cmake python3 patch zlib1g-dev libtiff-dev libjpeg62-turbo-dev \
                libopenjp2-7-dev libfreetype6-dev liblcms2-dev libwebp-dev libharfbuzz-dev libfribidi-dev libxcb1-dev > /dev/null
            "$JAVA_HOME/bin/graalpy" -m venv "$venv"
            source "$venv/bin/activate"
            for package in $PACKAGES; do pip install "$package"; done
            python -c "import numpy, requests, igraph; from PIL import Image; print(\"hydra-venv: ok\")"'
fi
