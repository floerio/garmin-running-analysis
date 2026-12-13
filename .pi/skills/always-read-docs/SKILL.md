---
name: always-read-docs
description: "[REQUIRED] Always load at the start of every session. Ensures the AI assistant reads key documentation files (README.md, PROJECT.md, DEPLOYMENT.md, .env_example) at the start of every session to maintain consistent knowledge across machines and sessions."
---

# Always Read Documentation Skill

## Purpose
This skill ensures that the AI assistant always reads the key documentation files at the start of every session for the garmin-running-analysis project. This maintains consistent knowledge across different machines and sessions.

## Behavior
When this skill is loaded (which should happen automatically at session start), the assistant will:

1. **Read README.md** - The main project documentation
2. **Read documentation/PROJECT.md** - The detailed project documentation  
3. **Read documentation/DEPLOYMENT.md** - Deployment instructions
4. **Check for any recent changes** in these files

## Implementation

This skill should be loaded automatically at the beginning of every session. The assistant should:

1. Always read the documentation files first before starting any work
2. Maintain awareness of the project's current state
3. Follow the documented architecture and conventions
4. Be aware of any recent changes or updates
5. **NEVER perform write or push operations on git without explicit user consent** - This is a critical rule for this project

## Usage

This skill is designed to be loaded automatically. No manual intervention is required once it's properly set up in the project.

## Files to Always Read

- `README.md` - Main project overview and quick start
- `documentation/PROJECT.md` - Detailed project documentation  
- `documentation/DEPLOYMENT.md` - Deployment instructions
- `.env_example` - Configuration template

## Benefits

- **Consistency**: All agents working on this project start with the same knowledge base
- **Cross-machine awareness**: Documentation is read regardless of which machine the agent is running on
- **Up-to-date knowledge**: Agents are always aware of the latest project state and conventions
- **Reduced onboarding**: No need to manually ask agents to read documentation
- **Safety**: Clear rule about git operations prevents unintended changes