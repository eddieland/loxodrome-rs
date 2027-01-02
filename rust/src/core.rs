//! The words of the engine. Only a module has them.

/// Declare the host words shared by generated modules. Each block
/// names a WebAssembly import module. The native build supplies stubs
/// so that it can describe rules without opening a map.
///
/// # Panics
/// Calling any generated native stub panics.
#[macro_export]
macro_rules! imports {
  ($($from:literal { $($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)* })*) => {
    $(
      #[cfg(target_arch = "wasm32")]
      #[link(wasm_import_module = $from)]
      unsafe extern "C" {
        $(pub safe fn $name($($value: $kind),*) -> $gives;)*
      }
      $(
        #[cfg(not(target_arch = "wasm32"))]
        pub fn $name($(_: $kind),*) -> $gives {
          panic!("a rule measures only as a module: build it for wasm32-unknown-unknown")
        }
      )*
    )*
  };
}

#[cfg(all(feature = "explain", target_arch = "wasm32"))]
imports! { "debug" { fault(code: i32) -> (); } }

imports! {
  "core" {
    name(thing: i32) -> i32;
    emit_begin(other: i32, along: i32) -> i32;
    emit_gap(reason: i32, about: i32, subject: i32, property: i32) -> i32;
    knows_height(ticket: i32, place: i32) -> i32;
    written(thing: i32, property: i32) -> i32;
    precedes(one: i32, other: i32) -> i32;
    search_bound() -> i32;
    rule_bound(direction: i32, reason: i32, subject: i32) -> i32;
      emit(other: i32, value: f64, place: i32) -> i32;
      emit_show(label: i32, place: i32) -> i32;
    kind(thing: i32) -> i32;
    rule_input(slot: i32) -> f64;
    rule_also(slot: i32, value:f64) -> i32;
    drawing_state(thing: i32, property: i32) -> i32;
    geometry_of(thing: i32, property: i32, survey: i32) -> i32;
      geometry_length(ticket: i32) -> f64;
      geometry_vertex(ticket: i32, position: i32) -> i32;
      vertex_height(place: i32, survey: i32) -> f64;
      geometry_size(ticket: i32) -> f64;
      geometry_holds(ticket: i32, place: i32) -> i32;
      number_of(thing: i32, property: i32) -> f64;
    text_of(thing: i32, property: i32) -> i32;
    text_ends_with(text: i32, part: i32, bytes: i32) -> i32;
    text_starts_with(text: i32, part: i32, bytes: i32) -> i32;
    text_contains(text: i32, part: i32, bytes: i32) -> i32;
    incoming(thing: i32, property: i32) -> i32;
    link_count(thing: i32, property: i32) -> i32;
    link_at(thing: i32, property: i32, at: i32) -> i32;
    links_to(thing: i32, property: i32, other: i32) -> i32;
    position_count(thing: i32) -> i32;
    place_on(thing: i32, position: i32) -> i32;
    geometry_height(ticket: i32, place: i32) -> f64;
    distance_to_thing(place: i32, thing: i32) -> f64;
    thing_distance(one: i32, other: i32) -> f64;
    place_distance(one: i32, other: i32) -> f64;
    place_thing(place: i32) -> i32;
    area_holds(area: i32, place: i32) -> i32;
    area_size(area: i32) -> f64;
    line_length(line: i32) -> f64;
    line_nearest(line: i32, place: i32) -> i32;
    along_open(field: i32, left: i32, right: i32) -> i32;
    along_change(profile: i32, over: f64) -> i32;
    along_slice(profile: i32, how: i32, a: f64, b: f64) -> i32;
    along_read(profile: i32, how: i32, offset: f64) -> i32;
    along_stat(profile: i32, how: i32, value: f64) -> f64;
    along_walk(profile: i32) -> i32;
    reading_length(reading: i32, after: i32) -> f64;
    reading_place(reading: i32, side: i32) -> i32;
    near_place(place: i32, kinds: i32, within: f64) -> i32;
    near_place_drawn(place: i32, kinds: i32, within: f64) -> i32;
    near_place_if_covered(place: i32, kinds: i32, within: f64) -> i32;
    near_thing(thing: i32, kinds: i32, within: f64) -> i32;
    near_thing_drawn(thing: i32, kinds: i32, within: f64) -> i32;
    near_thing_if_covered(thing: i32, kinds: i32, within: f64) -> i32;
    line_new() -> i32;
    line_add(line: i32, place: i32) -> i32;
    line_extend(line: i32, first: i32, last: i32) -> i32;
    line_has_extent(line: i32) -> i32;
    list_new() -> i32;
    list_add(list: i32, value: f64) -> i32;
    list_count(list: i32) -> i32;
    list_at(list: i32, at: i32) -> f64;
    unknown(reason: i32, about: i32, subject: i32, property: i32) -> i32;
    why() -> i32;
  }
  // The number that a text of the schema has on the open map, by its place in
  // the list of all of them.
  "text" {
    number(at: i32) -> i32;
  }
}
