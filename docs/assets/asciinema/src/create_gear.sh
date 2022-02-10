#!/usr/bin/env bash

echo -e "\e[1;32m❯\e[0m fw-beta gear create"
sleep 0.2

expect <<EOF
set send_human {.1 .3 1 .05 2}
spawn -noecho fw-beta gear create
expect "Label"
send_user -h -- "DICOM Modifier"
send -- "\r"
sleep 0.5
expect "Name"
send_user -h "dicom-modifier"
send "\r"
sleep 0.5
expect "Author"
send_user -h "Flywheel <support@flywheel.io>"
send "\r"
sleep 0.5
expect "Description"
send_user -h "Set PatientName to Anonymized"
send "\r"
sleep 0.5
expect "Sdk enabled"
send -h "\r"
sleep 0.5
expect "Cite"
send -h "\r"
sleep 0.5
expect "Enter image one of"
send -h "\r"
sleep 0.5
expect "Choose a gear template"
send_user -h "basic\r"
stty -echo
send "basic\r"
stty echo
sleep 0.5
expect "Choose a gear category"
send_user -h "converter\r"
stty -echo
send "converter\r"
stty echo
sleep 0.5
expect eof
EOF
sleep 0.2

echo -e "\e[1;32m❯\e[0m "
