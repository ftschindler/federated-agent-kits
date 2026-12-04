"""Writing a manifest: which file gets edited, and the edits themselves.

Reading a manifest uses both scopes, always. Writing picks one and gets asked,
which is the asymmetry DESIGN.md section 6 spends a paragraph on, so choosing
the file is a step with its own refusals rather than a flag somewhere in
`add`.

**Every edit here goes through the document, never through the text.** The
dataclasses a command reasons about are derived; the `CommentedMap` the manifest
was parsed into is what gets written back, so a pin moving cannot reflow the
thirty lines around it. That is also why each function hands back a freshly
parsed `Manifest` rather than a patched one: the file on disk and the
subscriptions in memory then cannot disagree, and an edit that produced
something unreadable is found here instead of on the next command.

**A kind block's shape is not a choice.** Skills and agents are mappings and
rules are a list, because only rules have an order (DESIGN.md section 6), and a
block created here is created in the shape its kind demands.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ruamel.yaml.comments import CommentedMap, CommentedSeq

from federated_agent_kits import manifest as manifests
from federated_agent_kits import schema
from federated_agent_kits.exits import UsageError
from federated_agent_kits.manifest import Kind, Manifest, Scope, Subscription


def empty() -> str:
    """The text of a manifest that is not there yet: the schema line, and the version.

    The schema line is written here and nowhere else. A file `akit` creates is a
    file nobody has an opinion about yet, so pointing an editor at the schema
    costs nothing; a file somebody already owns is one this tool only ever edits
    where it was asked to (DESIGN.md section 6), and a header appearing in a diff
    nobody asked for is exactly the surprise that rule is against.
    """
    return f"{schema.header()}\nversion: {manifests.BASELINE}\n"


@dataclass(frozen=True)
class Chosen:
    """The one manifest a writing command was pointed at."""

    path: Path
    scope: Scope
    manifest: Manifest
    existed: bool
    """Whether the file was there, so the command can say it created one."""


def blank(scope: Scope, path: Path) -> Manifest:
    """A manifest with nothing in it but the version, for a file that is not there yet."""
    return manifests.parse(empty(), scope=scope, path=path)


def _read_or_blank(path: Path, scope: Scope) -> Chosen:
    existed = path.is_file()
    found = manifests.read(path, scope=scope) if existed else blank(scope, path)
    return Chosen(path=path, scope=scope, manifest=found, existed=existed)


@dataclass(frozen=True)
class Wanted:
    """Which manifest a command was pointed at, as one value rather than five flags.

    The same shape as `render.Choices` and for the same reason: they are read
    together, and a caller that set one without considering the others is the
    bug this groups against.
    """

    only_global: bool = False
    only_project: bool = False
    named: Path | None = None
    user_path: Path | None = None
    creating: bool = True
    """Whether this command could write a manifest that is not there yet."""


#: Nobody named a file, which is what the four verbs get without a flag.
ANY = Wanted()


def choose(start: Path, wanted: Wanted = ANY) -> Chosen:
    """Which manifest this command acts on, with the refusals DESIGN.md section 6 asks for.

    The project's is what a command acts on when nobody said otherwise, and a
    project without one is an error naming the other two ways in rather than a
    quiet write to somebody's personal file: a subscription that lands in the
    project by accident shows up in `git status` within seconds, and one that
    lands in your own file shows up when a colleague clones and does not get it.

    **`creating` is what that refusal is for, so a command that cannot create
    one does not meet it.** `update` moves pins that are already written; a
    project with no manifest has none to move, which is an answer rather than a
    thing to be stopped over. Telling somebody to pass `--project` so the file
    can be created would be telling them to create an empty file for a command
    that has nothing to put in it.
    """
    if wanted.only_global and wanted.only_project:
        raise UsageError(
            "--global and --project ask for two different files.\n"
            "  Name one. Without either, this acts on this project's manifest."
        )
    yours = wanted.user_path or manifests.user_manifest_path()
    if wanted.named is not None:
        return _read_or_blank(wanted.named, Scope.USER if wanted.named == yours else Scope.PROJECT)
    if wanted.only_global:
        return _read_or_blank(yours, Scope.USER)
    root = manifests.worktree_root(start)
    if root is None:
        raise UsageError(
            f"{start} is not inside a git repository, so there is no project manifest here.\n"
            "  Run this with --global for the manifest on this machine, or --manifest <path> to name a file."
        )
    found = root / manifests.PROJECT_MANIFEST
    if not found.is_file() and not wanted.only_project and wanted.creating:
        raise UsageError(
            f"{root} has no {manifests.PROJECT_MANIFEST}.\n"
            "  Run this with --project to start one, or --global for the manifest on this machine."
        )
    return _read_or_blank(found, Scope.PROJECT)


def _reparsed(found: Manifest) -> Manifest:
    """The document back through the parser, so an edit cannot leave an unreadable file."""
    return manifests.parse(manifests.dump(found), scope=found.scope, path=found.path)


def _block(document: CommentedMap, kind: Kind) -> CommentedMap | CommentedSeq:
    """The kind's block, created in the shape that kind demands if it is not there.

    Placed before `harnesses:` when there is one, because the harness list reads
    as the file's footer and a block appended after it looks like an afterthought
    in a file somebody edits by hand.
    """
    found = document.get(kind.value)
    if isinstance(found, CommentedMap | CommentedSeq):
        return found
    fresh: CommentedMap | CommentedSeq = CommentedSeq() if kind in manifests.ORDERED else CommentedMap()
    keys = [str(key) for key in document]
    position = keys.index("harnesses") if "harnesses" in keys else len(keys)
    document.insert(position, kind.value, fresh)
    return fresh


def _entry_for(block: CommentedMap | CommentedSeq, key: str) -> tuple[CommentedMap, str] | None:
    """The mapping a key's kits live in, and the key, wherever the block's shape put it."""
    if isinstance(block, CommentedSeq):
        for item in block:
            if isinstance(item, CommentedMap) and key in item:
                return item, key
        return None
    return (block, key) if key in block else None


def _kit(name: str, rename: str | None) -> str | CommentedMap:
    """One kit as it is written: its name, or the mapping a kit that needs more becomes."""
    if rename is None:
        return name
    written = CommentedMap()
    written["name"] = name
    written["as"] = rename
    return written


def _appended(value: object, kit: str | CommentedMap) -> CommentedSeq:
    """An entry's value with one more kit in it, whatever shape it was written in.

    A value that is already a list keeps its own comments, which is what makes
    adding a second kit to an existing line boring.

    **A `{name:, as:}` mapping is rebuilt before it is wrapped**, and that is not
    tidiness. Such a value was written as a block directly under its key, so it
    carries the comment that sat beside that key. Moved into a sequence it keeps
    carrying it, and ruamel then emits the comment inside the new list item and
    folds the mapping onto one line:

        - https://example#abc:  # frozen: main
          -               # frozen: main
            name: writing as: felix

    which is not YAML. The copy keeps the keys, their order and their values and
    leaves the comment with the key it belongs to, which is where `_comment` is
    about to write it anyway.
    """
    listed = CommentedSeq()
    if isinstance(value, CommentedSeq):
        listed.extend(value)
        listed.ca.items.update(value.ca.items)
    elif isinstance(value, CommentedMap):
        rebuilt = CommentedMap()
        rebuilt.update(value)
        listed.append(rebuilt)
    else:
        listed.append(value)
    listed.append(kit)
    return listed


def _comment(node: CommentedMap, key: str, text: str | None) -> None:
    """Write or replace the comment beside a key, where and how the old one sat.

    Two things ruamel keeps inside the comment token rather than beside it: the
    column it starts at, which is the alignment somebody chose, and the newlines
    after it, the second of which is the blank line between two blocks. A
    replacement that rebuilt the token from the text alone would close that gap
    up and shift the comment left, in a file nobody asked us to reformat.
    """
    if text is None:
        return
    existing = node.ca.items.get(key)
    trailing = "\n"
    column = None
    if existing is not None and existing[2] is not None:
        token = existing[2]
        trailing = token.value[len(token.value.rstrip("\n")) :]
        column = token.start_mark.column
        del node.ca.items[key]
    node.yaml_add_eol_comment(f"# {text}{trailing}", key, column=column)


@dataclass(frozen=True)
class Entry:
    """One subscription as it is about to be written: where it goes and what it says."""

    kind: Kind
    key: str
    """The source with its pin already on it, which is what the manifest keys on."""

    name: str
    rename: str | None = None
    comment: str | None = None
    """What goes beside the key, saying what the pin follows. Nothing parses it."""


def subscribe(found: Manifest, entry: Entry) -> Manifest:
    """Write one subscription into a manifest, beside whatever else names that key."""
    document = found.document
    block = _block(document, entry.kind)
    kit = _kit(entry.name, entry.rename)
    key = entry.key
    found_at = _entry_for(block, key)
    if found_at is None:
        holder: CommentedMap = CommentedMap() if isinstance(block, CommentedSeq) else block
        holder[key] = kit
        if isinstance(block, CommentedSeq):
            block.append(holder)
        _comment(holder, key, entry.comment)
    else:
        node, at = found_at
        node[at] = _appended(node[at], kit)
        _comment(node, at, entry.comment)
    return _reparsed(found)


def _without(value: object, name: str, rename: str | None) -> object:
    """An entry's value with one kit taken out, or `None` when that was the last one."""

    def wanted(item: object) -> bool:
        if isinstance(item, CommentedMap):
            return str(item.get("name")) == name and (item.get("as") is None or str(item["as"]) == rename)
        return str(item) == name and rename is None

    if not isinstance(value, CommentedSeq):
        return None if wanted(value) else value
    kept = CommentedSeq(item for item in value if not wanted(item))
    if not kept:
        return None
    return kept[0] if len(kept) == 1 and not isinstance(kept[0], CommentedMap) else kept


def unsubscribe(found: Manifest, subscription: Subscription) -> Manifest:
    """Take one subscription out, and whatever became empty around it.

    A source key holding nothing goes, and so does a kind block holding no
    sources, because a manifest that accumulates empty scaffolding is a file
    somebody has to tidy by hand.
    """
    document = found.document
    kind = subscription.kind
    block = document[kind.value]
    entry = _entry_for(block, subscription.key)
    if entry is None:  # pragma: no cover - the caller found this subscription in this file
        raise UsageError(f"{found.path}: `{subscription.key}` is not in this manifest")
    node, at = entry
    remaining = _without(node[at], subscription.name, subscription.rename)
    if remaining is None:
        del node[at]
        node.ca.items.pop(at, None)
        if isinstance(block, CommentedSeq) and not node:
            block.remove(node)
    else:
        node[at] = remaining
    if not block:
        del document[kind.value]
        document.ca.items.pop(kind.value, None)
    left = _reparsed(found)
    if any(entry.source == subscription.source for entry in left.subscriptions):
        return left
    return forget_source(left, subscription.source)


def _rename_key(node: CommentedMap, old: str, new: str) -> None:
    """One key renamed where it stands, with its comment and the keys around it kept.

    ruamel has no rename, and assigning the new key would put it at the end of
    the block. The order of a manifest is the order somebody wrote it in, so the
    whole mapping is rebuilt in place and the comment index is moved with it.
    """
    if old == new:
        return
    items = list(node.items())
    comments = dict(node.ca.items)
    for key in list(node):
        del node[key]
    for key, value in items:
        node[new if key == old else key] = value
    node.ca.items.clear()
    for key, comment in comments.items():
        node.ca.items[new if key == old else key] = comment


def repin(found: Manifest, *, kind: Kind, key: str, pin: str, comment: str | None = None) -> Manifest:
    """Move one key's commit, and say in the comment what it now follows."""
    source, _ = manifests.split_pin(key)
    return rekey(found, kind=kind, key=key, to=f"{source}{manifests.PIN}{pin}", comment=comment)


def rekey(found: Manifest, *, kind: Kind, key: str, to: str, comment: str | None = None) -> Manifest:
    """Replace one key, pin included, with the kits under it and its place in the block kept.

    What `update` does when the branch a key followed has landed somewhere
    else: the source changes as well as the commit, and nothing else does.
    """
    block = found.document[kind.value]
    entry = _entry_for(block, key)
    if entry is None:  # pragma: no cover - the caller read this key out of this file
        raise UsageError(f"{found.path}: `{key}` is not in this manifest")
    node, at = entry
    _rename_key(node, at, to)
    _comment(node, to, comment)
    return _reparsed(found)


def describe_source(found: Manifest, source: str, origin: manifests.Origin) -> Manifest:
    """Write what is known about one source under `sources:`, raising the file's version to hold it.

    Placed before `harnesses:` for the reason a kind block is: the harness list
    reads as the file's footer.
    """
    document = found.document
    document["version"] = max(document["version"], manifests.SOURCES_VERSION)
    block = document.get(manifests.SOURCES)
    if not isinstance(block, CommentedMap):
        block = CommentedMap()
        keys = [str(key) for key in document]
        position = keys.index("harnesses") if "harnesses" in keys else len(keys)
        document.insert(position, manifests.SOURCES, block)
    about = CommentedMap()
    if origin.pull_request is not None:
        about[manifests.PULL_REQUEST] = origin.pull_request
    if origin.merges_into is not None:
        about[manifests.MERGES_INTO] = origin.merges_into
    if origin.releases is not None:
        about[manifests.RELEASES] = origin.releases
    block[source] = about
    return _reparsed(found)


def forget_source(found: Manifest, source: str) -> Manifest:
    """Take one source out of `sources:`, and the block with it when it was the last.

    The version stays where it is. Lowering it would be a second edit to a line
    nobody asked about, and a file at version 2 with no `sources:` is valid.
    """
    document = found.document
    block = document.get(manifests.SOURCES)
    if not isinstance(block, CommentedMap) or source not in block:
        return found
    del block[source]
    if not block:
        del document[manifests.SOURCES]
        document.ca.items.pop(manifests.SOURCES, None)
    return _reparsed(found)


def name_harness(found: Manifest, name: str, doors: Mapping[Kind, str] | None = None) -> Manifest:
    """Add a harness to the list, writing the list out when it was only implied.

    An absent `harnesses:` means `[detected]`, so the first `harness add` has to
    write both names: dropping the implied one would turn every harness on this
    machine off as a side effect of naming one more.

    **A harness that chose a destination is a mapping entry rather than a
    name**, and choosing one for a harness already listed rewrites that entry
    in place. So `akit harness add copilot-ci --rules instructions` is how a
    choice is changed as well as how it is made, and neither spelling of the
    entry is something somebody has to know to write by hand.
    """
    document = found.document
    if "harnesses" not in document:
        listed = CommentedSeq(manifests.DEFAULT_HARNESSES)
        listed.fa.set_flow_style()
        document["harnesses"] = listed
    named = document["harnesses"]
    written = _harness_entry(name, doors)
    for index, entry in enumerate(named):
        if _harness_named(entry) == name:
            named[index] = written
            return _reparsed(found)
    named.append(written)
    return _reparsed(found)


def _harness_named(entry: object) -> str:
    """The harness one list entry names, whichever of the two spellings it is."""
    if isinstance(entry, CommentedMap) and len(entry) == 1:
        return str(next(iter(entry)))
    return str(entry)


def _harness_entry(name: str, doors: Mapping[Kind, str] | None) -> str | CommentedMap:
    """One list entry: a bare name, or the mapping a harness that chose becomes.

    Flow style for the same reason the list itself is written that way: this is
    a short fact about one harness, and a block mapping three levels deep is a
    file somebody has to read carefully to change by hand.
    """
    if not doors:
        return name
    chosen = CommentedMap()
    for kind in Kind:
        if kind in doors:
            chosen[kind.value] = doors[kind]
    written = CommentedMap()
    written[name] = chosen
    chosen.fa.set_flow_style()
    written.fa.set_flow_style()
    return written


def unname_harness(found: Manifest, name: str) -> Manifest:
    """Drop a harness from the list, writing the implied list out first if it was implied."""
    document = found.document
    if "harnesses" not in document:
        listed = CommentedSeq(manifests.DEFAULT_HARNESSES)
        listed.fa.set_flow_style()
        document["harnesses"] = listed
    named = document["harnesses"]
    for index, entry in enumerate(named):
        if _harness_named(entry) == name:
            del named[index]
            break
    return _reparsed(found)


__all__ = [
    "ANY",
    "Chosen",
    "Entry",
    "Wanted",
    "blank",
    "choose",
    "describe_source",
    "empty",
    "forget_source",
    "name_harness",
    "rekey",
    "repin",
    "subscribe",
    "unname_harness",
    "unsubscribe",
]
