#!/usr/bin/env bash

wlr-randr --output HEADLESS-1 --custom-mode 640x480@60Hz --pos -640,0
~/Projects/TI84Display/venv/bin/python ~/Projects/TI84Display/mirror.py HEADLESS-1 >/dev/null 2>&1 &
disown
