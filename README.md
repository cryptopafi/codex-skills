# codex-skills

Public mirror of Pafi's local Codex skill library.

This repository tracks shareable personal Codex skills under the same `cryptopafi` GitHub namespace as the NexusOS skill library. The source install is `/Users/pafi/.codex/skills`; the local Git mirror is `/Users/pafi/.nexus/library/repos/codex-skills`.

## Scope

Included:

- Personal Codex skills with their `SKILL.md` files.
- Skill-local scripts, references, commands, assets, and helper files needed for those skills to run.
- Repo-level documentation and ignore rules.

Excluded:

- Codex system skills from `.system/`.
- Runtime output, state, pending queues, caches, and test artifacts.
- Secret-bearing files, local environment files, database files, archives, and generated logs.

## Validation

Every top-level skill in this mirror passed Codex's bundled quick validator at repo creation:

```bash
python3 /Users/pafi/.codex/skills/.system/skill-creator/scripts/quick_validate.py ./goalopt
```

Run the same command against any changed skill directory before committing.

## Relationship To Other Repos

- `cryptopafi/nexusos-skills` remains the NexusOS/Hermes skills library.
- `cryptopafi/codex-skills` is the Codex-native mirror for personal Codex skills.
