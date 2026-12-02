#!/usr/bin/env bash
#
# threads-cli installer — macOS / Linux (also works in Git Bash on Windows;
# for native Windows use install.ps1 instead).
#
#   curl -fsSL "https://raw.githubusercontent.com/quangdang46/threads_cli/main/install.sh" | bash
#
set -euo pipefail
umask 022

# === Config — all tunables in one place ===
PACKAGE="threads-cli"          # PyPI/dist name
BIN_NAME="threads"             # console script on PATH
OWNER="quangdang46"
REPO="threads_cli"
METHOD=""                      # auto-detect: uv | pipx | pip
PYTHON_BIN=""                  # auto-detect: python3 | python
VERSION=""                     # empty = latest GitHub release
EASY=0                         # append bin dir to shell rc files
VERIFY=0                       # run `threads version` after install
FROM_SOURCE=0                  # build from git tag instead of wheel
UNINSTALL=0
QUIET=0
DRY_RUN=0
CHECK=0
MAX_RETRIES=3
DOWNLOAD_TIMEOUT=120
LOCK_DIR="/tmp/${PACKAGE}-install.lock.d"
TMP=""

# === Logging ===
log_info()    { [ "$QUIET" -eq 1 ] && return; echo "[${PACKAGE}] $*" >&2; }
log_warn()    { echo "[${PACKAGE}] WARN: $*" >&2; }
log_success() { [ "$QUIET" -eq 1 ] && return; echo "✓ $*" >&2; }
die()         { echo "ERROR: $*" >&2; exit 1; }

# === Cleanup & lock ===
cleanup() { rm -rf "$TMP" "$LOCK_DIR" 2>/dev/null || true; }
trap cleanup EXIT
acquire_lock() {
    if mkdir "$LOCK_DIR" 2>/dev/null; then
        echo $$ > "$LOCK_DIR/pid"
        return 0
    fi
    die "Another install is running. If stuck: rm -rf $LOCK_DIR"
}

# === Args — supports both `--flag value` and `--flag=value` ===
while [ $# -gt 0 ]; do
    case "$1" in
        --method)       METHOD="$2";          shift 2;;
        --method=*)     METHOD="${1#*=}";      shift;;
        --version)      VERSION="$2";          shift 2;;
        --version=*)    VERSION="${1#*=}";      shift;;
        --python)       PYTHON_BIN="$2";       shift 2;;
        --python=*)     PYTHON_BIN="${1#*=}";   shift;;
        --easy-mode)    EASY=1;                shift;;
        --verify)       VERIFY=1;              shift;;
        --from-source)  FROM_SOURCE=1;          shift;;
        --uninstall)    UNINSTALL=1;            shift;;
        --dry-run)      DRY_RUN=1;              shift;;
        --check)        CHECK=1;                shift;;
        --quiet|-q)     QUIET=1;                shift;;
        -h|--help)
            cat <<EOF
Usage: install.sh [options]

Options:
  --method uv|pipx|pip   Install tool to use (auto-detected if omitted)
  --version TAG          GitHub release tag, e.g. v0.1.0 (default: latest)
  --python PATH          Python interpreter for pip installs
  --easy-mode            Add install dir to PATH in ~/.zshrc / ~/.bashrc
  --verify               Run 'threads version' after installing
  --from-source          Install from git tag instead of release wheel
  --uninstall            Remove threads-cli
  --dry-run              Print actions without making changes
  --check                Report install method, location, and version
  --quiet, -q            Suppress info output
  -h, --help             Show this help
EOF
            exit 0;;
        *) die "Unknown option: $1 (try --help)";;
    esac
done

run() {
    if [ "$DRY_RUN" -eq 1 ]; then
        log_info "DRY-RUN: $*"
        return 0
    fi
    "$@"
}

# === Tool detection ===
detect_python() {
    [ -n "$PYTHON_BIN" ] && return 0
    if command -v python3 >/dev/null 2>&1; then PYTHON_BIN="python3"
    elif command -v python >/dev/null 2>&1; then PYTHON_BIN="python"
    else PYTHON_BIN="python3"; fi
}

detect_method() {
    detect_python
    [ -n "$METHOD" ] && return 0
    if command -v uv >/dev/null 2>&1; then METHOD="uv"
    elif command -v pipx >/dev/null 2>&1; then METHOD="pipx"
    elif "$PYTHON_BIN" -m pip --version >/dev/null 2>&1; then METHOD="pip"
    else die "No installer found. Install uv (https://docs.astral.sh/uv/getting-started/installation/), pipx, or pip with Python >= 3.11."; fi
    log_info "Install method: $METHOD"
}

# === Uninstall ===
do_uninstall() {
    log_info "Uninstalling $PACKAGE..."
    if [ "$DRY_RUN" -eq 0 ]; then
        command -v uv >/dev/null 2>&1 && uv tool uninstall "$PACKAGE" >/dev/null 2>&1 || true
        command -v pipx >/dev/null 2>&1 && pipx uninstall "$PACKAGE" >/dev/null 2>&1 || true
        detect_python
        "$PYTHON_BIN" -m pip uninstall -y "$PACKAGE" >/dev/null 2>&1 || true
    else
        log_info "DRY-RUN: uv tool uninstall / pipx uninstall / pip uninstall $PACKAGE"
    fi
    for rc in "$HOME/.zshrc" "$HOME/.bashrc"; do
        [ -f "$rc" ] && sed -i "/threads-cli installer/d" "$rc" 2>/dev/null || true
    done
    log_success "Uninstalled $PACKAGE"
    exit 0
}

# === Check mode ===
do_check() {
    echo "Package : $PACKAGE ($OWNER/$REPO)"
    echo "Method  : ${METHOD:-auto}"
    for t in uv pipx "$PYTHON_BIN"; do
        [ -n "$t" ] && command -v "$t" >/dev/null 2>&1 && echo "  found: $t -> $(command -v "$t")"
    done
    detect_python
    if command -v "$PYTHON_BIN" >/dev/null 2>&1; then
        "$PYTHON_BIN" --version 2>&1 | sed 's/^/  /'
    fi
    if command -v "$BIN_NAME" >/dev/null 2>&1; then
        echo "  $BIN_NAME -> $(command -v "$BIN_NAME")"
        "$BIN_NAME" version 2>/dev/null | sed 's/^/  installed version: /' || true
    else
        echo "  $BIN_NAME not on PATH"
    fi
    exit 0
}

# === Version resolution — GitHub API, then redirect fallback ===
resolve_version() {
    [ -n "$VERSION" ] && return 0
    VERSION=$(curl -fsSL \
        --connect-timeout 10 --max-time 30 \
        -H "Accept: application/vnd.github.v3+json" \
        "https://api.github.com/repos/${OWNER}/${REPO}/releases/latest" \
        2>/dev/null | grep '"tag_name":' | sed -E 's/.*"([^"]+)".*/\1/') || true
    if [ -z "$VERSION" ]; then
        VERSION=$(curl -fsSL -o /dev/null -w '%{url_effective}' \
            "https://github.com/${OWNER}/${REPO}/releases/latest" \
            2>/dev/null | sed -E 's|.*/tag/||') || true
    fi
    [[ "$VERSION" =~ ^v[0-9] ]] || die "Could not resolve version (no GitHub releases yet?)"
    log_info "Latest release: $VERSION"
}

# === Download with retry + resume ===
download_file() {
    local url="$1" dest="$2"
    local partial="${dest}.part"
    local attempt=0
    while [ $attempt -lt $MAX_RETRIES ]; do
        attempt=$((attempt + 1))
        curl -fL \
            --connect-timeout 30 \
            --max-time "$DOWNLOAD_TIMEOUT" \
            --retry 2 \
            $( [ -s "$partial" ] && echo "--continue-at -" ) \
            $( [ "$QUIET" -eq 0 ] && [ -t 2 ] && echo "--progress-bar" || echo "-sS" ) \
            -o "$partial" "$url" \
          && mv -f "$partial" "$dest" && return 0
        [ $attempt -lt $MAX_RETRIES ] && { log_warn "Download failed, retrying in 3s..."; sleep 3; }
    done
    return 1
}

sha256_of() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | awk '{print $1}'
    else
        shasum -a 256 "$1" | awk '{print $1}'
    fi
}

verify_checksum() {
    local archive="$1" sidecar="$2"
    download_file "$sidecar" "$TMP/checksum.sha256" 2>/dev/null || return 0
    local expected actual
    expected=$(awk '{print $1}' "$TMP/checksum.sha256")
    actual=$(sha256_of "$archive")
    [ "$expected" = "$actual" ] || die "Checksum mismatch for $archive"
    log_info "Checksum verified"
}

# === Install commands per method ===
pip_extra_flags() {
    # Some distros (Debian/Ubuntu PEP 668) require --break-system-packages.
    if "$PYTHON_BIN" -m pip install --help 2>/dev/null | grep -q "break-system-packages"; then
        echo "--break-system-packages"
    fi
}

install_wheel() {
    local wheel="$1"
    case "$METHOD" in
        uv)   run uv tool install --force "$wheel" ;;
        pipx) run pipx install --force "$wheel" ;;
        pip)
            if [ "$DRY_RUN" -eq 1 ]; then
                log_info "DRY-RUN: $PYTHON_BIN -m pip install --user $wheel"
            else
                "$PYTHON_BIN" -m pip install --user "$wheel" \
                    || "$PYTHON_BIN" -m pip install --user $(pip_extra_flags) "$wheel"
            fi ;;
        *) die "Unknown method: $METHOD" ;;
    esac
}

install_from_source() {
    local spec="git+https://github.com/${OWNER}/${REPO}@${VERSION}"
    log_info "Installing from source: $spec"
    case "$METHOD" in
        uv)   run uv tool install --force "$spec" ;;
        pipx) run pipx install --force "$spec" ;;
        pip)
            if [ "$DRY_RUN" -eq 1 ]; then
                log_info "DRY-RUN: $PYTHON_BIN -m pip install --user '$spec'"
            else
                "$PYTHON_BIN" -m pip install --user "$spec" \
                    || "$PYTHON_BIN" -m pip install --user $(pip_extra_flags) "$spec"
            fi ;;
    esac
}

# === PATH helpers ===
bin_dir_candidates() {
    # Where did the console script land? Ask PATH first, then guess per method.
    hash -r 2>/dev/null || true
    if command -v "$BIN_NAME" >/dev/null 2>&1; then
        dirname "$(command -v "$BIN_NAME")"
        return 0
    fi
    case "$METHOD" in
        pip)
            local base
            base=$("$PYTHON_BIN" -m site --user-base 2>/dev/null || true)
            [ -n "$base" ] && echo "${base}/bin"
            ;;
        *) echo "$HOME/.local/bin" ;;
    esac
}

maybe_add_path() {
    local dir; dir=$(bin_dir_candidates | head -1)
    [ -z "$dir" ] && dir="$HOME/.local/bin"
    case ":$PATH:" in
        *":$dir:"*) log_info "$BIN_NAME is on PATH via $dir"; return 0;;
    esac
    if [ "$EASY" -eq 1 ]; then
        for rc in "$HOME/.zshrc" "$HOME/.bashrc"; do
            [ -f "$rc" ] && [ -w "$rc" ] || continue
            grep -qF "$dir" "$rc" && continue
            [ "$DRY_RUN" -eq 0 ] && \
                printf '\nexport PATH="%s:$PATH"  # threads-cli installer\n' "$dir" >> "$rc"
        done
        log_warn "PATH updated in shell rc files — restart your shell or: export PATH=\"$dir:\$PATH\""
    else
        log_warn "Add to PATH: export PATH=\"$dir:\$PATH\""
    fi
}

# === Loud stale-copy check ===
check_resolution() {
    hash -r 2>/dev/null || true
    local resolved expected actual
    resolved=$(command -v "$BIN_NAME" 2>/dev/null || true)
    [ -z "$resolved" ] && return 0
    expected=$("$resolved" version 2>/dev/null || true)
    actual="${VERSION#v}"
    if [ -n "$expected" ] && [ "$expected" != "$actual" ]; then
        log_warn "===================================================="
        log_warn "  '$BIN_NAME' resolves to an OLDER version!"
        log_warn "  PATH resolves to : $resolved ($expected)"
        log_warn "  just installed    : ${actual}"
        log_warn "  Fix: remove the old install or reorder PATH."
        log_warn "===================================================="
    fi
}

# === Main ===
main() {
    [ "$UNINSTALL" -eq 1 ] && do_uninstall
    [ "$CHECK" -eq 1 ] && do_check

    acquire_lock
    TMP=$(mktemp -d)
    detect_method

    resolve_version
    local wheel_version="${VERSION#v}"
    local wheel="threads_cli-${wheel_version}-py3-none-any.whl"
    local base_url="https://github.com/${OWNER}/${REPO}/releases/download/${VERSION}"

    if [ "$FROM_SOURCE" -eq 0 ]; then
        local archive="$TMP/$wheel" wheel_url="${base_url}/${wheel}"
        if download_file "$wheel_url" "$archive"; then
            verify_checksum "$archive" "${wheel_url}.sha256"
            install_wheel "$archive"
        else
            log_warn "Wheel download failed — falling back to source install..."
            install_from_source
        fi
    else
        install_from_source
    fi

    maybe_add_path
    [ "$VERIFY" -eq 1 ] && "$BIN_NAME" version || true
    check_resolution

    echo ""
    echo "✓ $PACKAGE installed ($VERSION)"
    echo ""
    echo "  Usage:"
    echo "    $BIN_NAME --help"
    echo "    $BIN_NAME version"
}

# curl|bash safety: buffer entire script before executing
if [[ "${BASH_SOURCE[0]:-}" == "${0:-}" ]] || [[ -z "${BASH_SOURCE[0]:-}" ]]; then
    { main "$@"; }
fi
