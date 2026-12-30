Kinds and drawings
==================

.. currentmodule:: loxodrome.rules

These are the base classes and helpers in ``loxodrome.rules``.
Use the classes in the generated ``kinds.py`` for your own schema.
A rule receives the objects for one judgement. Keep their ids if you
need them afterwards. The numeric handles expire.

Things on a map
---------------

.. autoclass:: Thing
   :members:

.. autoclass:: Point
   :members:
   :inherited-members:

.. autoclass:: Line
   :members:
   :inherited-members:

.. autoclass:: Area
   :members:
   :inherited-members:

.. autoclass:: Ground
   :members:

.. autoclass:: Place
   :members:
   :inherited-members:

.. autofunction:: position

Text and choices
----------------

Use ``part in text`` for a substring, ``text.startswith(part)`` for a prefix
and ``text.endswith(part)`` for a suffix. Either operand can come from
a text field or a choice. Handle an explicit ``None`` first.
See :ref:`the notice board example <notice-board>` for the byte limit.

Named drawings
--------------

.. autoclass:: GeoPoint
   :members:

.. autoclass:: GeoLine
   :members:

.. autoclass:: GeoLineZ
   :members:
   :inherited-members:

.. autoclass:: GeoLineMaybeZ
   :members:
   :inherited-members:

.. autoclass:: GeoPolygon
   :members:

.. autoclass:: Surveyed
   :members:
   :inherited-members:

.. autoclass:: MaybeSurveyed
   :members:
   :inherited-members:

Schema and links
----------------

.. autoclass:: Schema
   :members:

.. autofunction:: value

.. autofunction:: link

.. autofunction:: reverse

.. autodata:: loxodrome.rules.schema.Links

.. autofunction:: measurement

.. autofunction:: engine_word

Generated declarations
----------------------

.. autoclass:: loxodrome.rules.schema.Property
   :members:

.. autofunction:: loxodrome.rules.schema.schema_of
