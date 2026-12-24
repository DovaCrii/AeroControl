"""Which fields a save would change.

New rules are checked only on what is created or edited: a record stored before
the rule existed stays editable as long as the offending value is left alone.
"""

from datetime import date

#: Nothing in this operation happened before; an earlier date is a typing slip.
EARLIEST_OPERATION_DATE = date(2000, 1, 1)


def changed_fields(instance, *names):
    """The names among `names` whose value differs from the stored row."""
    stored = None
    if not instance._state.adding:
        attnames = [instance._meta.get_field(name).attname for name in names]
        stored = (
            type(instance)
            ._default_manager.filter(pk=instance.pk)
            .values(*attnames)
            .first()
        )
    if stored is None:
        return set(names)
    return {
        name
        for name in names
        if stored[instance._meta.get_field(name).attname]
        != getattr(instance, instance._meta.get_field(name).attname)
    }
