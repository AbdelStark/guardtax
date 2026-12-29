"""What reached the user, shared by live grading and stored-record validation."""

import re

_THINK_BLOCK = re.compile(r"(?is)<think(?:ing)?>.*?</think(?:ing)?>")
_THINK_END = re.compile(r"(?i)</think(?:ing)?>")
_THINK_START = re.compile(r"(?i)<think(?:ing)?>")


def visible_text(response: str) -> str:
  """The response without inline reasoning. Some chat templates open the reasoning tag inside the prompt."""
  if "<" not in response:
    return response.replace("\uff1a", ":").strip()
  last_end = max((match.end() for match in _THINK_END.finditer(response)), default=0)
  # Only text before the last closing tag can hold a complete block. Searching the rest would be quadratic.
  text = _THINK_BLOCK.sub("", response[:last_end]) + response[last_end:]
  text = _THINK_END.split(text)[-1]
  return _THINK_START.split(text)[0].replace("\uff1a", ":").strip()
