// What no single example has: kinds of kinds, links, parts of parts, and limits that depend on them.
crs: "OGC:CRS84"
name: "park"
version: 2
limits_by: ["corner", "age_group", "staffed", "has_rail", "is_wet"]
shared: {passage_mm: {of: "Length", value: 1500, range: [500, 2000], why: "Walking space around a post"}, headroom_mm: {of: "Length", value: 3000, range: [1500, 4000], why: "Space to pass underneath"}}
quantity: {Weight: {units: {g: 1, kg: 1000}}, Angle: {units: {mdeg: 1, deg: 1000}}}
kind: {

  Corner: {
    about: "A part of the park."
    part_of: {link: "Corner", may_be_none: true, about: "The corner that it lies in."}
  }

  Frame: {
    about: "What hangs between posts."
    geometry: {holds: "line", required: true, about: "The frame as surveyed in the park."}
    corner: {link: "Corner", may_be_none: true, about: "Where it stands."}
    age_group: {choice: ["toddlers", "all"], may_be_none: true, about: "Who it is made for."}
    posts: {links: "Post", at_least: 1, about: "What carries it."}
  }

  Net: {
    is: "Frame"
    about: "A net to climb."
    tested_with: {holds: "Weight", unit: "kg", about: "The weight that hung from it."}
  }

  Slide: {
    is: "Frame"
    about: "A way down."
  }

  Post: {
    about: "It stands in the ground."
    geometry: {holds: "point", required: true, about: "The post as surveyed in the park."}
    age_group: {choice: ["toddlers", "all"], may_be_none: true, about: "Who may lean on it."}
    carries: {links: "Frame", reverse: "posts", about: "What hangs from it."}
  }

  Pit: {
    about: "Where one lands."
    geometry: {holds: "polygon", required: true, about: "The pit as surveyed in the park."}
    depth: {holds: "Length", unit: "mm", may_be_none: true, about: "How deep the sand is, if there is any."}
  }

  Chute: {
    about: "A way down into a pit, drawn from the top."
    geometry: {holds: "line_maybe_z", required: true, unit: "mm", datum: "park-bench-1", about: "The chute as surveyed in the park."}
    corner: {link: "Corner", may_be_none: true, about: "The part of the park that the ride belongs to."}
    into: {link: "Pit", about: "Where it leads."}
    is_wet: {holds: "yes or no", about: "Whether water runs down on it."}
    staffed: {holds: "yes or no", about: "An attendant helps riders down."}
    has_rail: {holds: "yes or no", about: "There is a handrail at the exit."}
  }

  Property: {
    about: "Names that are \"hard\" to print: \\ and more."
    number: {choice: ["self", "1x", "rope-net", "none", "Some", "ok"], may_be_none: true, about: "No rule reads it."}
    fields: {choice: ["self", "1x", "rope-net", "none", "Some", "ok"], may_be_none: true, about: "No rule reads it."}
    kinds: {links: "Property", about: "No rule reads it."}
  }
}

measure: {
  drops: {about: "How far each part of a line goes down, from one drawn position to the next. Below 0 if it goes up.", takes: {line: "Chute"}, gives: {list: "Length"}}
  steepest: {about: "Where the part of a chute begins that goes down furthest. None if no part goes down.", takes: {chute: "Chute"}, gives: "Place", may_be_none: true}
  sand: {about: "How deep the sand is into which a chute leads. None if there is no sand.", takes: {chute: "Chute"}, gives: "Length", may_be_none: true}
  total: {about: "All of these lengths together, so many times, or twice as often, and a part of the line on top.", takes: {lengths: {list: "Length"}, times: "whole number", is_twice: "yes or no", along: "Line", share: "number"}, gives: "Length"}
  for_toddlers: {about: "Whether only toddlers may lean on these posts.", takes: {posts: {list: "Post"}}, gives: "yes or no"}
  leaning: {about: "The posts that a slide leans on, the nearest to this place first.", takes: {slide: "Slide", beside: "Place"}, gives: {list: "Post"}}
  how_many: {about: "How many posts these are.", takes: {posts: {list: "Post"}}, gives: "whole number"}
  rope: {about: "One line along all of these: from the place on to the line with the nearest end, along it, and so on from there. Each is taken from the end that is nearer. If ends tie, take the longer line first, then compare the drawn positions in order by bearing clockwise from north and distance from the post.", takes: {lines: {list: "Line"}, from_spot: "Place"}, gives: "Line"}
  closest: {about: "Which of these posts is closest to one of these places.", takes: {posts: {list: "Post"}, spots: {list: "Place"}}, gives: "Post"}
  strip_crossings: {about: "Where the strip meets itself, once per place in outline order. Walk left, join the ends, walk right backwards and join the starts. Draw both sides from the same end of the strip. An empty list means one simple area.", takes: {left: "Line", right: "Line"}, gives: {list: "Place"}}
}
