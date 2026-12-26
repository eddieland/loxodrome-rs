/** What `rules.ts` stands on: the words of the core, which take and give only numbers. */
declare module "core" {
  export function name(thing: number): number;
  export function kind(thing: number): number;
  export function number_of(thing: number, property: number): number;
  export function text_of(thing: number, property: number): number;
  export function link_count(thing: number, property: number): number;
  export function link_at(thing: number, property: number, at: number): number;
  export function position_count(thing: number): number;
  export function place_on(thing: number, position: number): number;
  export function place_height(place: number): number;
  export function place_distance(one: number, other: number): number;
  export function place_thing(place: number): number;
  export function area_holds(area: number, place: number): number;
  export function area_size(area: number): number;
  export function line_length(line: number): number;
  export function line_nearest(line: number, place: number): number;
  export function along_open(field: number, left: number, right: number): number;
  export function along_slice(profile: number, how: number, a: number, b: number): number;
  export function along_read(profile: number, how: number, offset: number): number;
  export function along_stat(profile: number, how: number, value: number): number;
  export function along_walk(profile: number): number;
  export function along_budget(steps: number): number;
  export function along_steps(): number;
  export function reading_length(reading: number, after: number): number;
  export function reading_place(reading: number, side: number): number;
  export function near_place(place: number, kinds: number, within: number): number;
  export function near_thing(thing: number, kinds: number, within: number): number;
  export function list_new(): number;
  export function list_add(list: number, value: number): number;
  export function list_count(list: number): number;
  export function list_at(list: number, at: number): number;
  export function why(): number;
  export function text_number(at: number): number;
  export function measure(name: string, ...given: number[]): number;
  export function fault(wrong: Error): never;
}
