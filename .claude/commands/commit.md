# Commit Changes

Commits staged changes using conventional commit format following the project's CLAUDE.md guidelines.

## Usage
```
/commit [message]
```

## Examples
```
/commit feat(api): add WebSocket reconnection
/commit fix(trading): handle order timeout
/commit docs: update setup instructions
```

## Implementation
This command will:
1. Check git status for staged changes
2. Create commit with conventional format including Claude Code attribution
3. Follow the project's commit conventions from CLAUDE.md

## Script
```bash
#!/bin/bash

# Get the commit message from arguments
MESSAGE="$*"

# If no message provided, show usage
if [ -z "$MESSAGE" ]; then
    echo "Usage: /commit <message>"
    echo "Example: /commit feat(api): add WebSocket reconnection"
    exit 1
fi

# Check if there are staged changes
if [ -z "$(git diff --cached --name-only)" ]; then
    echo "No staged changes to commit. Use 'git add' first."
    exit 1
fi

# Create commit with Claude Code attribution
git commit -m "$(cat <<'EOF'
$MESSAGE

🤖 Generated with [Claude Code](https://claude.ai/code)

Co-Authored-By: Claude <noreply@anthropic.com>
EOF
)"

echo "✅ Committed: $MESSAGE"
```