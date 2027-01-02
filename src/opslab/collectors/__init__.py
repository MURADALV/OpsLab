"""Collectors read raw values from the host, one area per module.

They never decide a status and never reject or correct a value: the validator and the
evaluator do that. A value that could not be read is returned as `Missing`, so one failed
source does not affect the others.
"""
