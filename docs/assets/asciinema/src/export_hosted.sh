#!/usr/bin/env bash

echo -e "\e[1;32m❯\e[0m fw-beta export hosted --wait fw://flywheel/Neuroscience 619b7d3ed8318e904afd785a"
sleep 0.1
fw-beta export hosted --wait fw://flywheel/Neuroscience 619b7d3ed8318e904afd785a
echo -e "\e[1;32m❯\e[0m"
