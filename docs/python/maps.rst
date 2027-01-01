Maps and judgements
===================

Loading rules
-------------

Import from ``loxodrome.rules.load``.

Use one Python process per project. A second project with the same module
names, such as ``words``, can get the first project's helpers, so open it
in a Python of its own.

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
