Writing rules
=============

.. currentmodule:: loxodrome.rules

Import these names from ``loxodrome.rules``. Import your own kinds from
``kinds`` after the first build. See :doc:`write` for a first rule.

Declare a rule
--------------

.. autofunction:: rule

.. autofunction:: pairs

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

.. _plain-checks:

Plain checks
------------

Plain checks are new. Existing rules that return ``Measured`` keep working.

Put the subjects first in the function signature, then the limits and
settings. Give the function the return type ``Result``. See
`Write a Python rule as plain checks <https://github.com/eddieland/loxodrome-rs/blob/main/docs/plain-checks.md>`_
for a complete rule and its examples.

.. autofunction:: limit

.. autofunction:: check

.. autoclass:: Comparison

.. autofunction:: at_most(reading, limit) -> Comparison

.. autofunction:: at_least(reading, limit) -> Comparison

.. autofunction:: below(reading, limit) -> Comparison

.. autofunction:: above(reading, limit) -> Comparison

.. data:: Result

   Write ``-> Result`` on the rule. With limits, return the :class:`Checked`
   answer from :func:`check`. Without limits, return :class:`Pass` or
   :class:`Fail`. Either kind of rule can return :class:`Skip` or
   :class:`Gap`, or finish with :class:`Done` after using :func:`emit`.

.. autoclass:: Checked

.. autoclass:: Pass

.. autoclass:: Fail

.. autoclass:: Skip

.. autoclass:: Gap

.. autoclass:: Done

.. autofunction:: distance

.. autofunction:: height_at(line, place) -> Length

.. autofunction:: knows_height(line, place) -> bool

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

.. autofunction:: m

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
