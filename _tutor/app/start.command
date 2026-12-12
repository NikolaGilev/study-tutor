#!/bin/bash
# Double-click this file to start the study tutor web app (all courses of the semester).
cd "$(dirname "$0")" || exit 1
exec python3 server.py "$@"
