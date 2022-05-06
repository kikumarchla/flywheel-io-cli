#!/usr/bin/env bash

echo -e "\e[1;32m❯\e[0m fw-beta job ls -u naterichman@flywheel.io -s failed -p 'scien/Gear Testing'"
sleep 0.2

fw-beta job ls -u naterichman@flywheel.io -s failed -p 'scien/Gear Testing'

sleep 0.2
echo -e "\e[1;32m❯\e[0m "
