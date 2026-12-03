"""Every command `akit` has, declared in one place, with the help it must carry.

DESIGN.md section 11 puts everything deterministic in the CLI so the skill does
not have to describe it, which only works if the help is good enough to be read
instead of the skill. That is a contract rather than an aspiration, so it is data
here and a test in `tests/test_help_contract.py` rather than prose somebody has
to remember while writing a new verb:

- one sentence saying what the command does;
- a paragraph saying what it writes and what it never writes;
- at least one worked example, with real-looking arguments;
- every flag and positional documented in one line, including what it refuses;
- a closing `Next:` line naming the command somebody usually runs after this one.

A verb whose task has not landed still carries all five. It has to: the help is
how somebody finds out the verb exists, and a placeholder that says nothing is
worse than no entry at all.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Argument:
    """One positional or one flag, and the single line that explains it."""

    spec: tuple[str, ...]
    """What argparse is handed: `("source",)` or `("--global",)`."""

    help: str
    """One line. For a flag that declines to do something, the line says so."""

    metavar: str | None = None
    action: str | None = None
    choices: tuple[str, ...] | None = None
    nargs: str | None = None
    dest: str | None = None

    @property
    def is_flag(self) -> bool:
        return self.spec[0].startswith("-")

    @property
    def takes_no_value(self) -> bool:
        """A flag is a switch unless it was given something that implies a value.

        Without this, `--manifest PATH` is handed to argparse as `store_true` and
        dies on the metavar it was also given, which is a crash at import time
        rather than a wrong answer - but only for the commands that have such a
        flag, so it is worth not relying on noticing.
        """
        return self.metavar is None and self.choices is None and self.nargs is None


@dataclass(frozen=True)
class Command:
    """One verb, with everything the help contract asks of it."""

    name: str
    summary: str
    """One sentence, no full stop needed, used as the one-line listing."""

    writes: str
    """A paragraph saying what lands on disk and what never does."""

    examples: tuple[str, ...]
    following: str
    """The `Next:` line: the command somebody usually runs after this one."""

    arguments: tuple[Argument, ...] = ()
    task: str | None = None
    """The implementation task this verb waits for, or `None` once it has landed."""

    @property
    def implemented(self) -> bool:
        return self.task is None


SCOPE_FLAGS: tuple[Argument, ...] = (
    Argument(("--global",), "Act on the global manifest instead of this project's", dest="global_scope"),
    Argument(("--project",), "Act on this project's manifest, which is the default"),
    Argument(("--manifest",), "Act on the manifest at this path, instead of finding one", metavar="PATH"),
)


COMMANDS: tuple[Command, ...] = (
    Command(
        name="list",
        summary="Show what you subscribed to, where it came from and where it was rendered",
        writes=(
            "Writes nothing at all and fetches nothing. It reads the two manifests, the "
            "render record and the files on disk, and reports a failure per line rather "
            "than stopping, because this is the command you run when something is already "
            "wrong. It never creates a cache entry for a source it cannot find, and it "
            "exits 0 even when a line reports a problem: `akit doctor` is the command that "
            "exits non-zero on a broken setup."
        ),
        examples=("akit list", "akit list --global --by-kind", "akit list --json"),
        arguments=(
            Argument(
                ("--by-kind",),
                "Group every skill together and then every rule, instead of by source",
                dest="by_kind",
            ),
            Argument(("--global",), "Report only the global manifest's subscriptions", dest="global_scope"),
            Argument(("--project",), "Report only this project's subscriptions"),
        ),
        following="akit render, to make the files on disk match what this listed",
    ),
    Command(
        name="discover",
        summary="Show what one source holds, without subscribing to any of it",
        writes=(
            "Writes no manifest, renders nothing and deletes nothing. It fetches, which "
            "`akit render --check` is the only other read-only command to do: a source this "
            "machine does not have is cloned "
            "into the same cache `akit add` and `akit render` read, so the subscription you "
            "make next needs no network and works offline. What the clone learned about "
            "whether the source needs credentials is written down, because that is only "
            "observable while fetching. It never edits a manifest and never writes into a "
            "harness's directories, so a source somebody just linked you is safe to look at."
        ),
        examples=(
            "akit discover ftschindler/federated-knowledge-skills",
            "akit discover borski/travel-hacking-toolkit --kind skill --verbose",
            "akit discover github.com/acme/kits --json",
        ),
        arguments=(
            Argument(("source",), "The repository to look inside, as a shorthand, a URL or a path"),
            Argument(("--kind",), "Only list this kind of part", choices=("skill", "rule", "agent")),
        ),
        following="akit add, to subscribe to one of the kits it listed",
    ),
    Command(
        name="add",
        summary="Subscribe to one kit from one source, and render it",
        writes=(
            "Writes one line into a manifest, pinned to the commit it resolved, and then "
            "renders. It clones the source into the cache if this machine does not have it "
            "yet. It never edits a manifest it was not pointed at, and it writes nothing at "
            "all if the kit is not in the source: a typo fails before the manifest is "
            "touched, listing what the source does hold. A `#<branch>` or `#<tag>` on a forge "
            "source is written into the key, so `akit update` follows it; a tag ending in a "
            "version, such as `writing/v1.2.0`, follows the newest release of that shape. "
            "Quote the `*`, or your shell will replace it with the contents of the directory "
            "you are standing in."
        ),
        examples=(
            "akit add ftschindler/federated-knowledge-skills fkb",
            "akit add acme/kits#writing/v1.2.0 writing",
            "akit add --global github.com/acme/kits writing --as house-style",
            "akit add --global github.com/acme/kits '*' --kind rule",
        ),
        arguments=(
            Argument(("source",), "The repository the kit lives in, as a shorthand, a URL or a path"),
            Argument(("name",), 'The kit to subscribe to, or "*" for every kit the source holds'),
            Argument(("--as",), "Render the kit under this name instead of its own", metavar="NAME", dest="rename"),
            Argument(("--kind",), "Only consider this kind of part", choices=("skill", "rule", "agent")),
            *SCOPE_FLAGS,
        ),
        following="akit list, to see what it rendered and where",
    ),
    Command(
        name="remove",
        summary="Drop one subscription, and withdraw the files it rendered",
        writes=(
            "Removes one line from a manifest and deletes the files the render record says "
            "that subscription explains. It writes nothing: what the rest of the manifest "
            "would render is counted and left to `akit render`. A rendered copy you edited "
            "by hand is left alone and named. A file not in the record is never touched, so "
            "a skill you wrote yourself survives. It refuses rather than guessing when both "
            "manifests subscribe to the name, and a name it cannot drop is answered with "
            "the invocation for every one it can."
        ),
        examples=("akit remove writing", "akit remove --global fkb", "akit remove --global --kind rule '*'"),
        arguments=(
            Argument(
                ("name",),
                'The subscription to drop, by the name the manifest gives it, quoting a "*"',
            ),
            Argument(
                ("--kind",),
                "Only drop a subscription of this kind, for a name used by two",
                choices=("skill", "rule", "agent"),
            ),
            *SCOPE_FLAGS,
        ),
        following="akit render, to bring the rest of the manifest up to date on disk",
    ),
    Command(
        name="harness",
        summary="Add or remove a harness by name, and render or withdraw for it",
        writes=(
            "Edits the `harnesses:` list in one manifest and then renders, or withdraws "
            "what that harness had rendered. It never edits a subscription, and removing a "
            "harness never deletes a file another harness still explains. `detected` is a "
            "name like any other and stays where it is. `--rules` and `--skills` pick between "
            "the destinations a harness offers, and naming one for a harness already listed "
            "moves what it renders rather than doing nothing."
        ),
        examples=(
            "akit harness add copilot-ci",
            "akit harness add copilot-ci --rules instructions",
            "akit harness remove copilot-vscode --global",
        ),
        arguments=(
            Argument(
                ("action",),
                "Whether to start or stop rendering for the harness",
                metavar="action",
                choices=("add", "remove"),
            ),
            Argument(("name",), "The harness, by the name its adapter registers"),
            Argument(
                ("--rules",),
                "Which of its destinations this harness takes rules through, where it offers more than one",
                metavar="name",
            ),
            Argument(
                ("--skills",),
                "Which of its destinations this harness takes skills through, where it offers more than one",
                metavar="name",
            ),
            *SCOPE_FLAGS,
        ),
        following="akit render, to see the harness pick the files up",
    ),
    Command(
        name="render",
        summary="Make the files each harness reads match what the manifests say",
        writes=(
            "Copies subscribed skills into the directories each harness reads, writes each "
            "rule either as a file of ours or as a marked block inside a file you also "
            "write in, rewrites the `.gitignore` marker block whole, and records everything "
            "it wrote with a hash. It deletes only what that record explains and whose bytes "
            "still match, so anything you wrote or edited yourself survives, and a block "
            "inside your `AGENTS.md` is taken out without the file around it being touched. "
            "It fetches nothing, which is why a render on a train is yesterday's render. "
            "A rendered kit is a copy, so a target that is already a symlink is refused rather "
            "than written through: the bytes would land wherever it points, and this tool deletes "
            "what it writes. `--prune` is the one deletion it cannot prove is safe, so it lists "
            "what it found and asks before taking any of it, and `--yes` is how a script answers. "
            "`--check` is the exception: it writes nothing, judges only what this project "
            "commits for the harnesses it names that have no machine, and fetches the pinned "
            "commits a fresh checkout has no cache for."
        ),
        examples=("akit render", "akit render --check", "akit render --project --harness opencode"),
        arguments=(
            Argument(
                ("--check",),
                "Write nothing and exit non-zero if what this project commits is out of date",
                action="store_true",
            ),
            Argument(
                ("--prune",),
                "Also delete plausible orphans; it lists them and asks first, since it cannot prove they are ours",
                action="store_true",
            ),
            Argument(
                ("--gitignore",),
                "Also write the ignore block of a repository that contains a global render root",
                action="store_true",
            ),
            Argument(
                ("--yes",),
                "Answer the question `--prune` asks, for a script that means it",
                action="store_true",
            ),
            Argument(
                ("--harness",),
                "Narrow to this harness; writes nothing to a manifest and deletes nothing",
                metavar="NAME",
                action="append",
            ),
            Argument(
                ("--no-harness",),
                "Exclude this harness; it deletes nothing, it only skips",
                metavar="NAME",
                action="append",
            ),
            Argument(
                ("--global",),
                "Only the global manifest's subscriptions, rendered to machine-level directories",
                dest="global_scope",
            ),
            Argument(("--project",), "Only this project's subscriptions, rendered inside it"),
        ),
        following="akit doctor, if anything it reported looked wrong",
    ),
    Command(
        name="update",
        summary="Fetch a source, move its pins, and show what moved",
        writes=(
            "Fetches new commits into the cache, rewrites the pin for every name under a "
            "key or for none of them, prints the diff of every part you subscribed to, and "
            "then renders. A part that disappeared stops that key and leaves its pin where "
            "it was, rather than silently rendering less than yesterday. It never moves the "
            "pin for some names under a key and not others, and it writes nothing at all "
            "when the fetch fails. A key following releases moves to the newest release "
            "tag of its series, and the diff is what changed between the two releases."
        ),
        examples=("akit update", "akit update fkb", "akit update fkb --to main"),
        arguments=(
            Argument(("name",), "The subscription to update; all of them when omitted", nargs="?"),
            Argument(
                ("--to",),
                "Follow this branch from now on, in the repository a pull request merges into",
                metavar="BRANCH",
            ),
            *SCOPE_FLAGS,
        ),
        following="akit list, to confirm the new pins",
    ),
    Command(
        name="doctor",
        summary="Say what is wrong with this setup, and which command fixes it",
        writes=(
            "Changes nothing, ever, which is what makes it safe to run when you do not know "
            "what is going on. It reads the manifests, the render record and the disk, and "
            "goes near the network only in the one case `render` does. It exits non-zero "
            "when it found something, and every finding names a command."
        ),
        examples=("akit doctor", "akit doctor --json"),
        arguments=(),
        following="whichever command the findings named",
    ),
    Command(
        name="help",
        summary="Explain one of the four things that are not commands",
        writes=(
            "Writes nothing and reads nothing but this package. The topics are the concepts "
            "a command's own help cannot carry: the manifest format, what counts as a "
            "source, how harnesses are named and detected, and what keeps a private kit out "
            "of a public repository."
        ),
        examples=("akit help manifest", "akit help privacy"),
        arguments=(
            Argument(
                ("topic",),
                "One of: manifest, sources, harnesses, privacy",
                metavar="topic",
                choices=("manifest", "sources", "harnesses", "privacy"),
            ),
        ),
        following="akit list, which is what most of these topics describe the input to",
    ),
)


BY_NAME: dict[str, Command] = {command.name: command for command in COMMANDS}


def unimplemented() -> list[str]:
    """The verbs that still exit 2. Empty by T12, asserted by a test written in T1."""
    return [command.name for command in COMMANDS if not command.implemented]


@dataclass(frozen=True)
class Topic:
    """One `akit help <topic>` page."""

    name: str
    summary: str
    body: str
    following: str
    see_also: tuple[str, ...] = field(default=())


TOPICS: tuple[Topic, ...] = (
    Topic(
        name="manifest",
        summary="The file you edit, and the two places it lives",
        body=(
            "A manifest says what you subscribed to and nothing about where a source is on\n"
            "this disk. There are two of them, in one format. The global one lives in your\n"
            "platform's config directory and says what is true of you on this machine. The\n"
            "project one, `.akit.yaml` beside a repository's `.git`, says what that project\n"
            "expects, and is committed. The project one adds to the global one; neither\n"
            "overrules the other, because each renders into its own scope and the two never\n"
            "write to the same place.\n"
            "\n"
            "So a name used in both is not a contest, it is two copies in two directories, and\n"
            "`akit list` and `akit doctor` report it rather than picking a winner. The fix is\n"
            "`as:`, which renders a kit under a different name. Rules are the one kind with an\n"
            "order: they are a list rather than a mapping, the global manifest's are read\n"
            "before a project's, and that order is what decides which of two contradicting\n"
            "rules wins.\n"
            "\n"
            "Each entry is a source key mapped to the kits you want from it, and a key may\n"
            "carry a `#<commit>` pin. The file is yours: comments, key order and layout\n"
            "survive every command that writes it.\n"
            "\n"
            "One more key, `harnesses:`, says who gets rendered for. It is a list of names,\n"
            "and an entry may be a mapping where a harness reads a kind from more than one\n"
            "place: `{copilot-ci: {rules: instructions}}`. See `akit help harnesses`.\n"
            "\n"
            "A last key, `sources:`, is written by `akit add` of a pull request or a release\n"
            "tag and needs `version: 2`. Under each source key it records `pr:`, the pull\n"
            "request, and `merges-into:`, the branch it lands on, so that `akit update` can\n"
            "follow the kit there once the pull request's branch is gone. For a release it\n"
            "records `releases:`, such as `writing/v*`, and `akit update` moves to the newest\n"
            "tag of that shape. See `akit help sources`.\n"
            "\n"
            "The format is published as a JSON Schema, so an editor can underline a mistake\n"
            "as you make it and a `check-jsonschema` hook can fail a commit that carries one.\n"
            "A manifest this command creates is written with the\n"
            "`# yaml-language-server: $schema=` line that points at it, and a file you started\n"
            "by hand takes the same line. Nothing in `akit` reads it: this is the reader, and\n"
            "what it refuses it refuses with a line and a fix. The README has the two lines\n"
            "to paste."
        ),
        following="akit list, which reads both manifests and tells you which scope each entry came from",
        see_also=("sources", "harnesses"),
    ),
    Topic(
        name="sources",
        summary="What a source is, and how parts are found inside one",
        body=(
            "A source is an ordinary git repository with `skills/`, `rules/` or `agents/` in\n"
            "it. It needs no manifest, no registration and no cooperation, and it never\n"
            "learns that you subscribed. A key names one in five forms: a forge shorthand, a\n"
            "forge URL, a git URL, a URL into a subdirectory, or a path on this disk.\n"
            "\n"
            "`akit add` and `akit discover` also take a GitHub pull request URL,\n"
            "`https://github.com/org/repo/pull/16`. They ask GitHub once, through `gh` or a\n"
            "`GH_TOKEN`, which branch it is and where it merges, and subscribe to that branch.\n"
            "From then on `akit update` follows the branch, and once the branch is deleted\n"
            "and its kits are found in the target, follows the target instead. When they\n"
            "are not, it stops and names `akit update <name> --to <branch>`. A branch with a\n"
            "slash in it is written `/tree/feat%2Fx/<directory>`, and `add` writes it that way\n"
            "for you.\n"
            "\n"
            "`owner/repo#<branch>` and `owner/repo#<tag>` are written the same way, as\n"
            "`/tree/<ref>`, so the key says what `akit update` follows. A tag that ends in a\n"
            "version, such as `writing/v1.2.0`, is a release: `akit add` records its series,\n"
            "`writing/v*`, and `akit update` moves to the highest version in it, ignoring\n"
            "commits on other branches and tags of other kits. A git URL or a path has no\n"
            "`/tree/` to write a ref into, so there `#<ref>` is only the commit it was, and\n"
            "`akit update` follows the default branch from it.\n"
            "\n"
            "Parts are found by walking the fixed directories for each kind, three levels\n"
            "deep, plus whatever directories an installed adapter declares. A part nearer the\n"
            "top shadows a deeper one of the same name. The root of the source is read for\n"
            "skills only, one level deep, so a repository that is one `SKILL.md` is a source\n"
            "while a repository's README stays documentation rather than becoming a rule.\n"
            "\n"
            "A remote source is cloned into your platform's cache directory, shallow, the\n"
            "first time anything needs it, and every spelling of one repository shares that\n"
            "one entry. A pin is checked out there, and a commit the shallow clone does not\n"
            "hold is fetched when it is asked for. `akit add`, `akit update` and `akit\n"
            "discover` are what fetch, and `akit render` clones a source the manifest pins\n"
            "that this machine has never seen. Everything else works from the cache, so a\n"
            "command run offline either answers from what this machine already has or says\n"
            "which source it was missing.\n"
            "\n"
            "A path source is read where it is and is never cloned, cached or pinned, which is\n"
            "what makes it the right key for a kit you are writing. A relative one resolves\n"
            "against the repository root, so it means the same on every machine, and a\n"
            "committed manifest may only name one that stays inside the repository.\n"
            "\n"
            "Cloning is also how a source is known to be private: the first attempt is made\n"
            "with your credentials taken away, and a source that needs them back is private\n"
            "from then on. Neither attempt ever asks you for them: a credential this machine\n"
            "already stores answers, and a source that would need you to type one is\n"
            "reported as unreachable, with the `git clone` to run by hand. See `akit help privacy` for what that classification is used for."
        ),
        following="akit add, which is how a source becomes a subscription",
        see_also=("manifest", "privacy"),
    ),
    Topic(
        name="harnesses",
        summary="How a harness is named, detected, and told apart from a source",
        body=(
            "A harness is a thing that reads kits: opencode, VS Code, a cloud agent running\n"
            "in CI. One adapter per harness answers where it keeps each kind, which shape it\n"
            "takes rules in, how a project anchor is computed, and how to tell it is\n"
            "installed. An adapter may decline a kind, and every adapter shipped today\n"
            "declines agents.\n"
            "\n"
            "Rules arrive in one of two shapes. A harness that reads a directory gets one\n"
            "file per rule, and promises nothing about which it reads first. A harness that\n"
            "reads one file, such as opencode's `AGENTS.md`, gets each rule between markers\n"
            "inside it, and that one does read them in the order your manifest lists them.\n"
            "`akit list` says which of the two each harness is, so nobody has to find out\n"
            "from behaviour.\n"
            "\n"
            "Detection is by evidence on this disk, never by what a repository contains. When\n"
            "detection is not enough, name the harness in a manifest's `harnesses:` list.\n"
            "`detected` is a name like any other in that list, so naming one more harness\n"
            "does not turn the rest off.\n"
            "\n"
            "Some harnesses read a kind from more than one place, and then the destination is\n"
            "yours to choose. An entry in the list becomes a mapping to say so:\n"
            "\n"
            "    harnesses: [detected, {copilot-ci: {rules: instructions}}]\n"
            "\n"
            "`akit harness add <name> --rules <where>` writes that entry, and writes it again\n"
            "to move a harness that is already listed, withdrawing what it left behind. A\n"
            "bare name takes the default, which is what almost every manifest wants. `akit\n"
            "list` names the destinations each harness offers and which one it is taking, and\n"
            "a name no harness offers is refused rather than quietly rendered somewhere else."
        ),
        following="akit list, which reports every harness it detected and which kinds each takes",
        see_also=("privacy",),
    ),
    Topic(
        name="privacy",
        summary="What keeps your employer's kits out of a public repository",
        body=(
            "A source is private when fetching it needed credentials, which is observable\n"
            "only while fetching and is therefore recorded when it happens. A target is\n"
            "public when any of its remotes resolves anonymously. No remote means private,\n"
            "and so does a remote that answers only with your credentials. A remote that\n"
            "cannot be reached at all is refused rather than guessed at.\n"
            "\n"
            "A private source's parts do not render into a public target, and a private\n"
            "source is not named in a public target's committed manifest. Both fail hard,\n"
            "naming the source and the target, and there is no `--force`. The check is per\n"
            "harness, not per repository: rendering a private kit for a laptop harness in a\n"
            "public repository commits nothing and is fine. Naming a harness with no machine\n"
            "is what starts committing things, and `akit harness remove` is what stops it.\n"
            "\n"
            "Your repository is only ever classified when a private source is about to be\n"
            "committed into it, so an ordinary render still needs no network.\n"
            "\n"
            "This is a guardrail, not a boundary. It judges a remote at the moment it runs,\n"
            "so it cannot help with a repository made public next month."
        ),
        following="akit doctor, which reports a committed render that would leak before you commit it",
        see_also=("harnesses",),
    ),
)

TOPICS_BY_NAME: dict[str, Topic] = {topic.name: topic for topic in TOPICS}
