Writing rules
=============

.. currentmodule:: loxodrome.rules

Import these names from ``loxodrome.rules``. Import your own kinds from
``kinds`` after the first build. See :doc:`write` for a first rule.

Declare a rule
--------------

.. autofunction:: rule

.. autoclass:: When

.. autoclass:: AtMost
   :members:

.. autoclass:: AtLeast
   :members:

.. autoclass:: Below
   :members:

.. autoclass:: Above
   :members:

.. autoclass:: Band
   :members:

.. autoclass:: Input
   :members:

.. autofunction:: setting

.. autofunction:: also

Return an answer
----------------

.. autoclass:: Measured
   :members:

.. autofunction:: emit

.. autoexception:: NoVerdict

.. autoexception:: SchemaError

.. autofunction:: logarithm

.. autofunction:: square_root

Test an example
---------------

.. autoclass:: Example
   :members:

.. autofunction:: draw

.. autoclass:: Drawn
   :members:

.. autofunction:: fails

.. autofunction:: no_verdict

Quantities and units
--------------------

See :doc:`rounding` for how arithmetic on lengths and decoding floats
can lose a fraction before a survey height is checked.

.. autofunction:: mm

.. autofunction:: meters

.. autoclass:: Length
   :members:

.. autoclass:: Quantity
   :members:

Find neighbours
---------------

.. autofunction:: in_order

.. autofunction:: reachable

.. autofunction:: is_drawn

.. autofunction:: near

.. autofunction:: near_drawn

.. autofunction:: near_if_covered

.. autofunction:: incoming

Measure along lines
-------------------

.. autofunction:: line_through

.. autofunction:: nearest_gap

.. autofunction:: paired_gap

.. autofunction:: height_above

.. autofunction:: heights

.. autoclass:: Profile
   :members:

.. autoclass:: Reading
   :members:

Rule declarations
-----------------

The following objects live in ``loxodrome.rules.rule``. Its ``Judge`` is
the type of a measuring function. To run a loaded rule, use
:class:`loxodrome.rules.run.Judge`.

.. currentmodule:: loxodrome.rules.rule

.. autoclass:: Limit
   :members:

.. autoclass:: Rule
   :members:

.. autoclass:: Expected
   :members:

.. autodata:: Value

.. autodata:: Judge

.. autofunction:: rules_in

.. autofunction:: section
