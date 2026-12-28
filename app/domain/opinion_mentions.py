"""Resolve @mentions in a topic opinion against building people."""

from __future__ import annotations


def _norm(value: str) -> str:
    return " ".join((value or "").casefold().split())


def _boundary_ok(after: str) -> bool:
    if not after:
        return True
    char = after[0]
    return not (char.isalnum() or char in {"_", "-"})


def _typed_query(after: str) -> str:
    chars: list[str] = []
    for char in after:
        if char.isalnum() or char in {" ", "'", "-", "."}:
            chars.append(char)
            continue
        break
    return _norm("".join(chars))


def mentioned_user_ids(body: str, people: list[tuple[str, str]]) -> list[str]:
    """Return user ids mentioned with @ in the opinion body.

    A full name wins. A shorter unique prefix such as ``@don jorge`` also
    matches ``Don Jorge Pérez`` when only one person starts that way.
    """
    text = body or ""
    if "@" not in text:
        return []
    ranked = sorted(
        ((user_id, _norm(name)) for user_id, name in people if _norm(name)),
        key=lambda item: len(item[1]),
        reverse=True,
    )
    found: list[str] = []
    seen: set[str] = set()
    lowered = text.casefold()
    index = 0
    while True:
        at = lowered.find("@", index)
        if at < 0:
            break
        after = lowered[at + 1 :]
        matched_id = ""
        for user_id, name in ranked:
            if after.startswith(name) and _boundary_ok(after[len(name) :]):
                matched_id = user_id
                break
        if not matched_id:
            query = _typed_query(after)
            if len(query) >= 2:
                hits = [
                    user_id
                    for user_id, name in ranked
                    if name == query or name.startswith(f"{query} ")
                ]
                unique = list(dict.fromkeys(hits))
                if len(unique) == 1:
                    matched_id = unique[0]
        if matched_id and matched_id not in seen:
            seen.add(matched_id)
            found.append(matched_id)
        index = at + 1
    return found
