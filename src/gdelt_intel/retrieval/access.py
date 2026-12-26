"""Who may read a passage. The one place where that is written down for a search (rule S2).

Every search puts this into its own SQL, before anything is ordered or cut off. So what somebody may
not read is never fetched, and nothing about it shows, not even that something is missing. For what
stands in tables, the database's row security says the same once more (`db/migrations`, rule S3).
"""

from __future__ import annotations

from gdelt_intel.auth.context import RequestAuthContext, allowed_roles

#: What everybody may read, also without a company: the news. `c` is the table of passages.
PUBLIC = "c.tenant_id = 'global_public' AND c.access_role = 'public'"

#: What belongs to one's own company, as far as one's role goes.
OWN = "c.tenant_id = %s AND c.access_role = ANY(%s)"

#: Both together. A search may also ask for the two one after the other (`dense.py` says why).
MAY_READ = f"""(
              ({PUBLIC})
              OR ({OWN})
          )"""


def may_read(auth_ctx: RequestAuthContext) -> tuple[str, list[str]]:
    """The two values that `OWN` waits for. They come from the signed token alone (rule S1)."""
    return auth_ctx.tenant_id, list(allowed_roles(auth_ctx.role))
