#!/usr/bin/env bash
# UserPromptSubmit: remind Claude to check the repo's skills before replying.
cat >/dev/null
printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":"Before replying or editing, scan available skills in `.claude/skills/`, invoke only the 1–2 directly relevant ones via the Skill tool, and skip any that do not apply."}}'
