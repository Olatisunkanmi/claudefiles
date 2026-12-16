---
name: setup
allowed-tools: Bash, Read
description: Install or update this Claude Code configuration by running install.sh
---

Run `install.sh` from the claudefiles repo: the current directory if it contains this repo's `install.sh`, otherwise `~/claudefiles`. If neither exists, ask where the repo is cloned.

Report what it linked, what it moved to backups, and any missing tools it listed. Offer `--with-tools` if `uv` is installed. Finish by reminding the user to restart Claude Code.
