#!/usr/bin/env bash

echo -e "\e[1;32m❯\e[0m fw-beta gear --disable file-classifier"
sleep 0.2

expect <<EOF
spawn -noecho fw-beta gear --disable file-classifier
expect "Enter the gear number(s) to disable:"
sleep 0.5
send -- "1-7\r"
expect eof
EOF
sleep 0.2

echo -e "\e[1;32m❯\e[0m "
