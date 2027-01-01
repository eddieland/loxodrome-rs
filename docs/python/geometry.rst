Distances and shapes
====================

.. currentmodule:: loxodrome

Import these names from ``loxodrome``. For a worked comparison, see
:doc:`distances`. For a point inside a rule, see :class:`loxodrome.rules.Point`.

Positions and paths
-------------------

.. autoclass:: Point
   :members:

.. autoclass:: Point3D
   :members:

.. autoclass:: LineString
   :members:

.. autoclass:: BoundingBox
   :members:

.. autoclass:: Polygon
   :members:

.. autoclass:: Ellipsoid
   :members:

.. autodata:: EARTH_RADIUS_METERS
   :no-value:

Distances and bearings
----------------------

.. autofunction:: geodesic_distance

.. autofunction:: geodesic_distance_on_ellipsoid

.. autofunction:: geodesic_distance_3d

.. autofunction:: geodesic_with_bearings

.. autofunction:: geodesic_with_bearings_on_ellipsoid

.. autoclass:: GeodesicResult
   :members:

Web Mercator
------------

.. autofunction:: web_mercator_project

.. autofunction:: web_mercator_unproject

.. autoclass:: WebMercatorPoint
   :members:

.. autodata:: WEB_MERCATOR_MAX_LATITUDE_DEGREES
   :no-value:

Hausdorff distance
------------------

.. autofunction:: hausdorff

.. autofunction:: hausdorff_directed

.. autofunction:: hausdorff_clipped

.. autofunction:: hausdorff_directed_clipped

.. autofunction:: hausdorff_3d

.. autofunction:: hausdorff_directed_3d

.. autofunction:: hausdorff_clipped_3d

.. autofunction:: hausdorff_directed_clipped_3d

.. autofunction:: hausdorff_polygon_boundary

.. autoclass:: HausdorffWitness
   :members:

.. autoclass:: HausdorffDirectedWitness
   :members:

Errors
------

.. autoexception:: GeodistError

.. autoexception:: InvalidGeometryError

.. autoexception:: EmptyPointSetError

.. autoexception:: InvalidLatitudeError

.. autoexception:: InvalidLongitudeError

.. autoexception:: InvalidAltitudeError

.. autoexception:: InvalidDistanceError

.. autoexception:: InvalidRadiusError

.. autoexception:: InvalidEllipsoidError

.. autoexception:: InvalidBoundingBoxError

Tuple types
-----------

Import these type aliases from ``loxodrome.types``.

.. automodule:: loxodrome.types

.. currentmodule:: loxodrome.types

.. autodata:: Latitude

.. autodata:: Longitude

.. autodata:: Meters

.. autodata:: AltitudeM

.. autodata:: Point

.. autodata:: Point3D

.. autodata:: LineString

.. autodata:: BoundingBox
