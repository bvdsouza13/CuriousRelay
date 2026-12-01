"""Register every canonical table before migrations and isolated test creation."""

from sqlalchemy import ForeignKeyConstraint, UniqueConstraint

from . import agents, application, identity, lifecycle, social  # noqa: F401
from .base import Base

# Child-owned records carry both identifiers. A child's foreign key must agree
# with the household even for privileged queue and maintenance connections.
_children = Base.metadata.tables["children"]
_children.append_constraint(UniqueConstraint("household_id", "id", name="uq_children_household_id"))
for _table in Base.metadata.tables.values():
    if {"household_id", "child_id"}.issubset(_table.c.keys()) and _table.name != "agent_proposals":
        _table.append_constraint(
            ForeignKeyConstraint(
                ["household_id", "child_id"],
                ["children.household_id", "children.id"],
                name=f"fk_{_table.name}_tenant_child",
            )
        )
