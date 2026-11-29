"""Errors the demo service raises for the routes to turn into HTTP responses."""


class DemoLimitReached(Exception):

    """Too many demo users were made from this address in the last hour, or by everyone today."""


class DemoMessagesUsedUp(Exception):

    """This demo user has sent every chat message the demo allows."""
