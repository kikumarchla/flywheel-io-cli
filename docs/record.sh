#!/usr/bin/env bash
test -z "$TRACE" || set -x
set -eu
USAGE="Usage:
  $0 [COMMAND] [DST]

Record output of the given command.
"

read -ra ORIG_TERMSIZE <<<"$(stty size)"
WORK_DIR=$(mktemp -d)

main() {
    echo "$*" | grep -Eqvw -- "-h|--help|help" || { echo "$USAGE"; exit; }
    SOURCE=$(readlink -f "$1")
    DEST=$(readlink -f "$2")
    log "Recording output"
    trap cleanup INT EXIT
    stty rows 30;
    stty columns 100;
    cd "$WORK_DIR" || exit
    # Partially based on: https://blog.waleedkhan.name/automating-terminal-demos/
    expect <<EOF
set send_human {0.1 0.2 3 0.05 1}
set CTRLC \003

proc expect_prompt {} {
    expect "❯ "
}

proc run_command {cmd} {
    send -h "\$cmd"
    sleep 1
    send "\r"
}

proc send_text_to_interactive_process {key {addl_sleep 1}} {
    send -h "\$key"
    expect -timeout 1
    sleep \$addl_sleep
}

spawn asciinema rec --overwrite -c "PS1=\"❯ \" bash --norc" "$DEST"
expect_prompt
source "$SOURCE"
EOF
}


cleanup() {
    stty rows "${ORIG_TERMSIZE[0]}" columns "${ORIG_TERMSIZE[1]}"
    rm -rf "$WORK_DIR"
    exit $?
}


# logging and formatting utilities
log() { printf "\e[32mINFO\e[0m %s\n" "$*" >&2; }
err() { printf "\e[31mERRO\e[0m %s\n" "$*" >&2; }
die() { err "$@"; exit 1; }
quiet() { "$@" >/dev/null 2>&1; }


main "$@"
