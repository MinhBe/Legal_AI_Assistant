# Local research-only excerpts from jokerhung/aiSocialTeam
# commit 41713334dc52f085e6a3f77655d4973788498003
# server/botteam/runtime.py; upstream license not established; no public redistribution.
import re

def norm_brief(text: str) -> str:
    return re.sub(r"[^\w]+", " ", text.lower()).strip()


def escape_notes(text: str) -> str:
    """A model- or person-written imitation of the envelope's opening marker is defused; only the harness opens one."""
    return re.sub(r"\[\s*From\b", "[​From", text or "")


def envelope(who: str, what: str, authority: str, body: str) -> str:
    """`[From <who> · <what> · <authority>]` then the text. Written from stored data, never from model text."""
    return f"[From {escape_notes(who)} · {what} · {authority}]\n{escape_notes(body)}"


