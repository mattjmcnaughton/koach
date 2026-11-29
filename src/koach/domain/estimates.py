"""Estimate marks: which of a row's values are estimates (D10, constitution 1.5).

Each table whose values can be estimated keeps `estimated`, the names of its
columns whose values are estimates. This one function decides the marks after
a write, so only the person can clear a mark:

- the person's write clears the mark on each column it sets, and leaves the
  others alone;
- an agent's (or a device's) write adds the marks it sends and never clears
  one, even when it writes the same value or re-estimates it;
- a column set to absent loses its mark, whoever writes it, because an
  unknown value is not an estimate of anything (1.1).
"""

from collections.abc import Collection, Mapping


def marks_after(
    current: Collection[str],
    written: Mapping[str, object],
    marked: Collection[str],
    *,
    by_person: bool,
) -> frozenset[str]:
    """The marks after a write of `written` (column -> new value).

    `marked` names the columns the writer marks as estimates; a person's write
    marks nothing, so it is ignored for one. A column in `marked` that the
    write does not set is ignored too: a mark names a value written with it.
    """
    marks = set(current)
    if by_person:
        marks -= written.keys()
    else:
        marks |= {column for column in marked if column in written}
    return frozenset(column for column in marks if written.get(column, ...) is not None)
