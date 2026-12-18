#!/bin/sh
#
# Create an archive with ansible-cmdb and all its dependencies, for machines
# without internet access. It supports every Linux (glibc) x86_64 and aarch64
# system with one of the Python versions below.
#
# Usage: contrib/build_offline.sh <ansible_cmdb wheel> <output dir>
#
# Requires pip and internet access.
#

set -e

PYTHONS="3.10 3.11 3.12 3.13 3.14"
ARCHS="x86_64 aarch64"

if [ $# -ne 2 ]; then
    echo "Usage: $0 <ansible_cmdb wheel> <output dir>" >&2
    exit 1
fi

WHEEL=$1
VERSION=$(basename "$WHEEL" | cut -d- -f2)
NAME="ansible-cmdb-$VERSION-offline-linux"
mkdir -p "$2"
OUT_DIR=$(cd "$2" && pwd)

TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT
PKG_DIR="$TMP_DIR/$NAME/packages"
mkdir -p "$PKG_DIR"
cp "$WHEEL" "$PKG_DIR/"

# jsonxs is only published as source. It's pure Python, so a single wheel works
# everywhere.
python3 -m pip wheel -q --no-deps --wheel-dir "$PKG_DIR" "jsonxs>=0.1"

# pip resolves the dependencies from the metadata of the wheel itself
for python in $PYTHONS; do
    for arch in $ARCHS; do
        echo "Downloading dependencies for Python $python on $arch"
        python3 -m pip download -q --only-binary=:all: \
            --python-version "$python" --implementation cp \
            --platform "manylinux2014_$arch" --platform "manylinux_2_17_$arch" \
            --find-links "$PKG_DIR" --dest "$PKG_DIR" "$WHEEL"
    done
done

cat > "$TMP_DIR/$NAME/INSTALL.txt" <<END
ansible-cmdb $VERSION and its dependencies, for Linux (glibc) on x86_64 and
aarch64 with Python $(echo "$PYTHONS" | sed 's/ /, /g').

To install it without internet access, preferably in a virtual environment:

    pip install --no-index --find-links packages ansible-cmdb
END

tar -C "$TMP_DIR" -czf "$OUT_DIR/$NAME.tar.gz" "$NAME"
echo "Created $OUT_DIR/$NAME.tar.gz"
