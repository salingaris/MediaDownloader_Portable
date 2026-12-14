#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

mkdir -p "$SCRIPT_DIR/Downloads"

# Handle noexec USB mounts by executing binaries/scripts via a temp dir if needed
TEST_BIN="/tmp/umd_exec_test_$$"
printf '#!/usr/bin/env sh\nexit 0\n' > "$TEST_BIN"
chmod +x "$TEST_BIN" 2>/dev/null || true
if ! "$TEST_BIN" >/dev/null 2>&1; then
    export UMD_NOEXEC_TMP="/tmp/umd_portable_${USER:-user}"
    mkdir -p "$UMD_NOEXEC_TMP"
    chmod 700 "$UMD_NOEXEC_TMP"
fi
rm -f "$TEST_BIN"

PYTHON_BIN=""
for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
        PYTHON_BIN="$candidate"
        break
    fi
done

if [[ -z "$PYTHON_BIN" ]]; then
    echo "[ERROR] Python 3.10+ is required to run Universal_Manager.py."
    exit 1
fi

exec "$PYTHON_BIN" "$SCRIPT_DIR/Source/Universal_Manager.py"