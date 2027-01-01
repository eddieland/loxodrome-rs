Maps and judgements
===================

Loading rules
-------------

Import from ``loxodrome.rules.load``.

Python remembers imports by name. You can reopen a park or open two parks
with distinct package names. If Python already knows a name like ``words``
from another folder, ``Use`` and ``schema_at`` raise ``SchemaError`` even
if no rule uses that file. Open the other park in a separate Python process
or notebook kernel, or give the packages different names.

.. automodule:: loxodrome.rules.load
   :members: Use, Loaded, schema_at

Judging rows
------------

Import from ``loxodrome.rules.run``. See :doc:`tables` for the project
used in the example under :meth:`loxodrome.rules.run.Judge.all`.

.. automodule:: loxodrome.rules.run
   :members:

Working in pieces
-----------------

Import from ``loxodrome.rules.pieces``.

.. automodule:: loxodrome.rules.pieces
   :members: Pieces

Saved runs
----------

Import from ``loxodrome.rules.keep``.

.. automodule:: loxodrome.rules.keep
   :members: keep, replay

Checking examples
-----------------

Import from ``loxodrome.rules.check``.

.. autofunction:: loxodrome.rules.check.check

Reading and sharing inspection files
------------------------------------

Import from ``loxodrome.rules.report``.

.. autofunction:: loxodrome.rules.report.read_snapshot

Import from ``loxodrome.rules.report.louvre``.

.. automodule:: loxodrome.rules.report.louvre
   :members: publish, PublishError, Published

Time limits
-----------

Import from ``loxodrome.rules.limit``.

.. autofunction:: loxodrome.rules.limit.within

Measurement modules
-------------------

Import from ``loxodrome.rules.measurement``.

.. currentmodule:: loxodrome.rules.measurement

.. autoclass:: Asked
   :members:

.. autoclass:: Unknown
   :members:

.. autofunction:: edited

.. autofunction:: editions

.. autofunction:: named_in

.. autofunction:: raise_fault
