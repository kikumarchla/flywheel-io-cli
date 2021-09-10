#!/usr/bin/env bash
test -z "$TRACE" || set -x
set -euo pipefail

cat >/usr/bin/fw <<'EOF'
#!/usr/bin/env bash
exec python -I -m fw_cli.main "$@"
EOF

chmod +x /usr/bin/fw

test -z "${FW_CLI_API_KEY:-}" || fw login

exec "$@"
