"""Tests that the demo cleanup deletes every table a user owns, each child before the table it points at, without touching a database."""

from sqlalchemy import Table

from app.db import models
from app.db.session import Base
from app.features.demo.cleanup import BY_CONVERSATION, BY_USER, DELETE_ORDER


ENDS_WITH_PARENT = {"CASCADE", "SET NULL"}


def blocking_parents(table: Table) -> set[str]:

    """Names of the tables this table points at with a key that stops the parent row from being deleted first."""

    return {
        key.column.table.name
        for key in table.foreign_keys
        if (key.ondelete or "").upper() not in ENDS_WITH_PARENT and key.column.table.name != table.name
        }


def owned_tables() -> set[str]:

    """Every table with a user_id, plus every table that points at one of those with a blocking key, found by repeating until nothing new is added."""

    tables = Base.metadata.tables
    owned = {name for name, table in tables.items() if "user_id" in table.c and name != "users"}

    while True:

        found = {
            name
            for name, table in tables.items()
            if name not in owned and name != "users" and blocking_parents(table) & owned
            }

        if not found:
            return owned

        owned |= found


def test_every_owned_table_is_deleted() -> None:

    """The delete list names exactly the tables a user's rows can live in, so a new table cannot be forgotten."""

    assert models.User.__tablename__ == "users"

    listed = [model.__tablename__ for model, _ in DELETE_ORDER]

    assert len(listed) == len(set(listed))
    assert set(listed) == owned_tables()


def test_children_are_deleted_before_parents() -> None:

    """Each table is deleted before any table it points at with a blocking key."""

    position = {model.__tablename__: index for index, (model, _) in enumerate(DELETE_ORDER)}

    for model, _ in DELETE_ORDER:

        for parent in blocking_parents(model.__table__) & position.keys():
            assert position[model.__tablename__] < position[parent], f"{model.__tablename__} must go before {parent}"


def test_each_step_has_the_column_it_filters_on() -> None:

    """A step by user filters on user_id and a step by conversation filters on conversation_id."""

    for model, scope in DELETE_ORDER:

        column = {BY_USER: "user_id", BY_CONVERSATION: "conversation_id"}[scope]

        assert column in model.__table__.c, f"{model.__tablename__} has no {column}"
