"""Freehand: skills in directories it reads, rules in AGENTS.md files.

Freehand is an interactive agent harness that runs locally. It reads skills from
a directory structure and instructions from AGENTS.md files at both user and
project scope.

**Skills** are directories containing a SKILL.md file with YAML frontmatter
(name, description). Freehand looks in:
- User scope: `~/.freehand/skills` and `~/.agents/skills`
- Project scope: `.agents/skills` (shared with other harnesses) and
  `.freehand/skills` (Freehand-specific)

**Rules** are YAML frontmatter blocks in AGENTS.md (or CLAUDE.md as fallback).
The user-scope file is `~/.freehand/AGENTS.md`. Project-scope files are found
from the git root down to the current directory, with the first of AGENTS.md or
CLAUDE.md being used at each level.

**Agents are declined**, like all adapters shipped in 1.0. The format Freehand
uses for agents is not documented here; T13 fills this in from real agents.

**Every path is a snapshot**, checked against Freehand's source code in
session.py: skill_dirs(), project_files(), user_file(), and PROJECT_FILES.
"""

from __future__ import annotations

from federated_agent_kits.adapters.adapter import Adapter, Destination, RuleShape
from federated_agent_kits.manifest import Kind, Scope

#: The shared skills directory, read by Freehand and all other harnesses.
#: We write here so a skill wanted by two harnesses is one copy
#: (DESIGN.md section 7).
SKILLS = ".agents/skills"
FREEHAND_SKILLS = ".freehand/skills"
SKILL_DIRECTORIES: tuple[str, ...] = (SKILLS, FREEHAND_SKILLS)

#: User-scope skills: Freehand reads both, we write to the shared one.
USER_SKILLS = ".agents/skills"
USER_SKILL_DIRECTORIES: tuple[str, ...] = (".freehand/skills", SKILLS)

#: The files Freehand reads as project instructions, in priority order.
#: AGENTS.md is the primary name; CLAUDE.md is the fallback.
PROJECT_RULES = "AGENTS.md"
USER_RULES = ".freehand/AGENTS.md"

#: Question 7. The .freehand directory in home means Freehand has run here.
EVIDENCE: tuple[str, ...] = (".freehand",)

ADAPTER = Adapter(
    name="freehand",
    summary="Freehand, on this machine",
    has_a_machine=True,
    destinations={
        (Kind.SKILL, Scope.USER): (Destination(write=USER_SKILLS, read=USER_SKILL_DIRECTORIES),),
        (Kind.SKILL, Scope.PROJECT): (Destination(write=SKILLS, read=SKILL_DIRECTORIES),),
        (Kind.RULE, Scope.USER): (Destination(write=USER_RULES),),
        (Kind.RULE, Scope.PROJECT): (Destination(write=PROJECT_RULES),),
    },
    rule_shape=RuleShape.SHARED_FILE,
    orders_rules=True,
    evidence=EVIDENCE,
)

__all__ = ["ADAPTER"]
