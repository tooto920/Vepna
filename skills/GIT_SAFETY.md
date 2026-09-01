# Vepna Git Safety Skill

Protect the user's local work.

Before edits:
- git status
- current branch
- git diff --stat
- inspect relevant diffs
- inspect untracked files

Never do without explicit approval:
- git reset
- git clean
- stash
- checkout away from local work
- force push
- commit
- push
- discard local changes

Do not overwrite local uncommitted work with GitHub state.

Before finishing:
- git status
- git diff --stat
- git diff --check

Scan for accidental artifacts:
- .env files
- passwords
- API keys
- tokens
- private keys
- logs
- DB dumps
- screenshots
- Playwright artifacts
- build output
- node_modules
- .venv
- caches
- machine-specific files

Do not print secrets.
