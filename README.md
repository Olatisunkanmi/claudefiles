# Claude Code Files

Portable configuration for Claude Code — skills, commands, hooks, sounds, and settings deployed to `~/.claude/`. Think dotfiles, but for Claude.

## Quick Start

On a new computer, install [Claude Code](https://claude.com/claude-code), `git`, `node` and `jq`, then:

```bash
git clone https://github.com/Olatisunkanmi/claudefiles.git ~/claudefiles
~/claudefiles/install.sh
```

Restart Claude Code. Agents, skills, commands, rules, hooks, sounds, helper scripts, settings and plugins are all in place.

- **Keep the folder.** Files are symlinked to it, so `git -C ~/claudefiles pull` updates everything. Re-run `install.sh` when files are added.
- **Nothing is deleted.** Existing files that are in the way move to `~/.claude/backups/`, and existing settings win over the repo's.
- **Optional tools:** `./install.sh --with-tools` also installs the `spec-helper` and `claude-memory` CLIs. The `cm-*` memory skills and the `mine.*` spec workflow depend on them. It needs [uv](https://docs.astral.sh/uv/).

Not included: logins, MCP connections, chat history and memory.

## Sources

- Most `mine.*`, `i-*` and `cm-*` skills, the `bin/` scripts, `packages/`, and many agents and rules come from [NodeJSmith/Claudefiles](https://github.com/NodeJSmith/Claudefiles) (at `2ae9d36`).
- Five agents are adapted from [msitarzewski/agency-agents](https://github.com/msitarzewski/agency-agents) (MIT). Each names its source file.

## What Gets Installed

`install.sh` links the following into place:

### Agents (`~/.claude/agents/`)
Specialist subagents. `rules/common/agents.md` decides which requests go to which agent.

### Rules (`~/.claude/rules/common/`)
Instructions loaded in every session.

### Helper scripts (`~/.local/bin/`)
Command-line tools from `bin/` that the skills and rules call.

### Skills (`~/.claude/skills/`)
Custom Claude Code skills that extend functionality. Each skill has a `SKILL.md` file with YAML frontmatter.

### Commands (`~/.claude/commands/`)
Global slash commands that work across all projects. Each command is a `.md` file with YAML frontmatter defining:
- `name` - The command name
- `allowed-tools` - Tools the command can use
- `description` - What the command does

### Hooks (`~/.claude/hooks/`)
Event-driven scripts that execute during Claude Code sessions:
- **SessionStart** - Runs when Claude Code starts
- **UserPromptSubmit** - Runs when you submit a prompt
- **Stop** - Runs when Claude Code stops
- **PostToolUse** - Runs after tool execution
- **PreToolUse** - Runs before tool execution

### Sounds (`~/.claude/sounds/`)
Audio feedback for various Claude Code events (`.wav` files).

### Plugins
Installed by Claude Code from the `enabledPlugins` list in `settings.json`.

## Architecture

- **`install.sh`** - Links everything into `~/.claude/` and merges `settings.json`
- **`/setup`** - Runs `install.sh` from inside Claude Code
- **Platform detection** - Automatically configures platform-specific settings (macOS/Linux)

## Directory Structure

```
~/.claude/
├── agents/           # Specialist subagents
├── rules/common/     # Always-loaded rules
├── skills/           # Custom Claude Code skills
├── commands/         # Global slash commands  
├── hooks/           # Event-driven scripts
├── sounds/          # Audio feedback files
├── CLAUDE.md        # Global Claude Code instructions
└── settings.json    # Claude Code settings (auto-merged)
```

## Requirements

- **Claude Code** - This configuration is built specifically for Claude Code
- **Git** - For cloning and version control
- **Platform**: macOS or Linux
  - macOS: Uses `afplay` for audio
  - Linux: Uses `aplay` for audio

## Usage

### Discovering Skills
```bash
find ~/.claude/skills -name "SKILL.md"
```

### Available Commands
After setup, you'll have access to global commands like:
- `/mine.status` - Branch, tasks and last commit at a glance
- `/mine.review` - Run both code reviewers on the current branch
- `/setup` - Re-run the installer

### Sound Feedback
The system provides audio feedback for various events:
- Startup sounds when Claude Code starts
- Random response sounds when you submit prompts  
- Completion sounds when tasks finish

## Customization

### Adding New Skills
1. Create a directory in `skills/`
2. Add a `SKILL.md` file with YAML frontmatter:
   ```yaml
   ---
   name: "My Skill"
   description: "What this skill does"
   ---
   ```

### Adding New Commands
1. Create a `.md` file in `commands/`
2. Add YAML frontmatter:
   ```yaml
   ---
   name: "mycommand"
   allowed-tools: ["Read", "Write", "Bash"]
   description: "What this command does"
   ---
   ```

### Modifying Hooks
Edit the `hooks` section in `settings.json` to customize event-driven behavior.

## Development

- **`.resource/`** - Contains source materials (gitignored, not deployed)
- When adding content from `.resource/`, copy and adapt rather than symlink
- All configuration follows the conventions defined in `CLAUDE.md`

## Troubleshooting

### Audio Not Working
Check that your platform has the required audio player:
- **macOS**: `afplay` (built-in)
- **Linux**: `aplay` (install via package manager)

### Hooks Not Executing  
Verify hook scripts have execute permissions:
```bash
chmod +x ~/.claude/hooks/*
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add your skills, commands, or configurations
4. Test with `HOME="$(mktemp -d)" ./install.sh`
5. Submit a pull request

---

For more detailed information, see the main `CLAUDE.md` file and individual component documentation.
