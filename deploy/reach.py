"""Run inside the container: does an encrypted connection to Claude work? Costs nothing.

    docker exec --interactive demo python - < deploy/reach.py

A wrong key is fine. What must not happen is that the connection itself fails, because then every
answer would be "not enough evidence", and nobody would know why.
"""

import anthropic

try:
    anthropic.Anthropic(max_retries=2).models.list()
    print("Claude was reached, and the key works.")
except anthropic.AuthenticationError:
    print("Claude was reached. The key doesn't work.")
except anthropic.APIConnectionError as error:
    raise SystemExit(f"Claude can't be reached: {error.__cause__!r}") from error
