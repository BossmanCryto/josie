#!/bin/sh
# Package the audited Python module in a single POSIX shell file.
set -eu
cd "$(dirname "$0")/.."
cat <<'HEADER'
#!/bin/sh
set -eu
umask 077
if ! command -v python3 >/dev/null 2>&1; then
    if command -v apk >/dev/null 2>&1 && [ "$(id -u)" = 0 ]; then
        apk add --no-cache python3 ca-certificates
    else
        echo "Install Python 3.8+ and CA certificates first." >&2
        exit 1
    fi
fi
python3 -c 'import ssl, sys; sys.exit(0 if sys.version_info >= (3,8) else "Python 3.8+ required")'
dir="$HOME/.local/share/josie-live"
mkdir -p "$dir"
file="$dir/josie_live.py"
tmp=$(mktemp "$dir/install.XXXXXX")
trap 'rm -f "$tmp"' EXIT
cat > "$tmp" <<'JOSIE_PYTHON'
HEADER
cat python/josie_live.py
cat <<'FOOTER'
JOSIE_PYTHON
python3 -I -c 'import sys; compile(open(sys.argv[1],"rb").read(),sys.argv[1],"exec")' "$tmp"
if [ -e "$file" ] && ! cmp -s "$file" "$tmp"; then
    cp "$file" "$tmp.previous"
    echo "Previous version saved at $tmp.previous"
fi
mv "$tmp" "$file"
echo "Installed. Reopen with: python3 -I ~/.local/share/josie-live/josie_live.py session"
if [ "$#" = 0 ]; then set -- session; fi
exec python3 -I "$file" "$@"
FOOTER
