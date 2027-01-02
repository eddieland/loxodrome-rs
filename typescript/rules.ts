// What a rule in TypeScript uses. Nothing here knows a kind of thing: `lox-schema typescript` prints those of a schema.
// What begins with `_` is for that file and for what builds and tests rules.

import * as core from "core";

// Quantities. Each is a type of its own, and `<` compares two of one kind.

/** A number with a unit. Those of a schema are printed beside its kinds, with `units`: what each counts in the smallest. */
export abstract class Quantity<Name extends string, Unit extends string> {
  /** Only for the type checker, for which two classes with the same insides would be the same. */
  declare protected readonly ofKind: Name;
  /** In the smallest unit. */
  readonly base: number;

  /** Rounded to the smallest unit. Without `unit`: so many of the smallest, as they are. */
  constructor(count: number, unit?: Unit) {
    this.base = unit === undefined ? count : whole(count * unitsOf(this)[unit]!);
  }
  valueOf(): number {
    return this.base;
  }
  plus(other: this): this {
    return this.made(this.base + other.base);
  }
  minus(other: this): this {
    return this.made(this.base - other.base);
  }
  times(count: number): this {
    return this.made(this.base * count);
  }
  dividedBy(parts: number): this {
    if (parts === 0) throw new RangeError("division by zero");
    return this.made(this.base / parts);
  }
  /** This as a part of another, such as 0.5. 0 of nothing. */
  partOf(whole: this): number {
    return whole.base === 0 ? 0 : this.base / whole.base;
  }
  abs(): this {
    return this.made(Math.abs(this.base));
  }
  /** The larger one. */
  max(other: this): this {
    return other.base > this.base ? other : this;
  }
  /** The smaller one. */
  min(other: this): this {
    return other.base < this.base ? other : this;
  }
  /** Use this and not `===`, which asks whether both are the same object. */
  equals(other: this): boolean {
    return this.base === other.base;
  }
  /** How many of a unit. */
  count(unit: Unit): number {
    return this.base / unitsOf(this)[unit]!;
  }
  private made(base: number): this {
    return new (this.constructor as new (base: number) => this)(base);
  }
}

const unitsOf = (quantity: object) => (quantity.constructor as unknown as { units: Record<string, number> }).units;

/** Half away from zero. */
const whole = (count: number): number => Math.sign(count) * Math.round(Math.abs(count));

type LengthUnit = "um" | "mm" | "cm" | "m" | "km" | "in" | "ft";

/** A length: `mm(300)`, `meters(1.5)` or `new Length(7, "ft")`. */
export class Length extends Quantity<"Length", LengthUnit> {
  static readonly units = { um: 1, mm: 1e3, cm: 1e4, m: 1e6, km: 1e9, in: 25_400, ft: 304_800 };

  /** Only for drawing a survey. Keep a fraction lost on conversion to micrometres. */
  readonly _given?: { count: number; unit: LengthUnit; of: "Length" };
  constructor(count: number, unit?: LengthUnit) {
    super(count, unit);
    if (unit !== undefined && this.count(unit) !== count) this._given = { count, unit, of: "Length" };
  }
}

export const mm = (count: number): Length => new Length(count, "mm");
export const meters = (count: number): Length => new Length(count, "m");

// What is not known. A property that nobody filled in throws this, and the rule has no verdict.

/** By their numbers. What a measurement said is handed on as `as_said`. */
const REASONS = [
  "missing_value", "missing_link", "missing_thing", "missing_height", "too_short", "not_in_data", "as_said", "beyond_reach",
  "arithmetic", "cannot_measure", "horizon",
] as const;
export type Reason = Exclude<(typeof REASONS)[number], "as_said">;

/** Not for a rule: the tests judge with these lines as Node runs them. */
export class _Unknown extends Error {
  readonly numbers: readonly [reason: number, about: number, subject: number, property: number];

  constructor(reason: Reason | "as_said", subject: number, property?: number | "text") {
    super(reason);
    const about = property === "text" ? 0 : property === undefined ? 1 : 2;
    this.numbers = [REASONS.indexOf(reason), about, subject, typeof property === "number" ? property : 0];
  }
}

/** This thing does not allow a verdict: `throw noVerdictOn("too_short", swing)`. */
export const noVerdictOn = (reason: Exclude<Reason, "beyond_reach">, thing: Thing): Error => new _Unknown(reason, thing._number);

// Things on a map, and what can be measured on them. The core does it.

/** A place on a thing: a drawn position, or one between two of them. */
export class Ground {
  readonly _number: number;

  constructor(number: number) {
    this._number = number;
  }
  declare protected readonly ground: true;

  /** Plan distance to a place or a whole drawing, zero inside an area. */
  distanceTo(other: Ground | Thing): Length {
    if (other instanceof Ground) return new Length(core.place_distance(this._number, other._number));
    return drawingDistance(core.distance_to_thing(this._number, other._number));
  }
}

export class Surveyed extends Ground {
  heightUm(): number {
    const h = core.vertex_height(this._number, 1);
    if (Number.isNaN(h)) throw new _Unknown("missing_height", core.place_thing(this._number));
    return h;
  }
}

const issued = Symbol("issued by the engine");
class Geometry {
  readonly _number: number;
  constructor(token: typeof issued, number: number) {
    this._number = number;
    if (token !== issued) throw new Error("invalid geometry");
  }
}
export function _geometry<T extends Geometry>(thing: Thing, column: number, survey: number,
    view: new (token: typeof issued, ticket: number) => T): T | null {
  const ticket = core.geometry_of(thing._number, column, survey);
  return ticket === -1 ? null : new view(issued, ticket);
}
export class GeoPoint extends Geometry {
  place(): Ground { return new Ground(core.geometry_vertex(this._number, 0)); }
}
export class GeoLine extends Geometry {
  start(): Ground { return new Ground(core.geometry_vertex(this._number, 0)); }
  end(): Ground { return new Ground(core.geometry_vertex(this._number, -1)); }
  length(): Length { return new Length(core.geometry_length(this._number)); }
}
class Survey extends GeoLine {
  knowsHeight(point: Ground): boolean {
    return core.knows_height(this._number, point._number) === 1;
  }
  heightAt(point: Ground): Length {
    const h = core.geometry_height(this._number, point._number);
    if (Number.isNaN(h)) throw new _Unknown("missing_height", core.place_thing(point._number));
    return new Length(h);
  }
}
export class GeoLineZ extends Survey {
  override start(): Surveyed { return new Surveyed(core.geometry_vertex(this._number, 0)); }
  override end(): Surveyed { return new Surveyed(core.geometry_vertex(this._number, -1)); }
}
export class MaybeSurveyed extends Ground {
  heightUm(): number | null {
    const h = core.vertex_height(this._number, 2);
    return Number.isNaN(h) ? null : h;
  }
}
export class GeoLineMaybeZ extends Survey {
  override start(): MaybeSurveyed { return new MaybeSurveyed(core.geometry_vertex(this._number, 0)); }
  override end(): MaybeSurveyed { return new MaybeSurveyed(core.geometry_vertex(this._number, -1)); }
}
export class GeoPolygon extends Geometry {
  holds(point: Ground): boolean { return core.geometry_holds(this._number, point._number) === 1; }
  squareMeters(): number { return core.geometry_size(this._number); }
}

export class Place extends Ground {}

/** Something with an id. The kinds of a schema are classes below it. */
export class Thing {
  /** Name of the kind in the data. */
  static readonly _drawing: readonly [string,string] | null = null;
  static readonly _table: string = "";
  /** Numbers of the kinds that it can be. */
  static readonly _kinds: readonly number[] = [];
  /** For each property its name in the data. */
  static readonly _names: Readonly<Record<string, string>> = {};
  readonly _number: number;

  constructor(number: number) {
    this._number = number;
  }
  /** Whether both are the same thing. `===` asks for the same object, and there can be two of one thing. */
  equals(other: Thing): boolean {
    return this._number === other._number;
  }
  /** Let a finding name this too. What is judged is always named. */
  nameInFinding(): void {
    core.name(this._number);
  }
  /** Does this end own the pair in a symmetric search? */
  precedes(other: Thing): boolean {
    return core.precedes(this._number, other._number) === 1;
  }
  /** Count forward entries without following them. */
  written(link: Link<Thing, Thing>): number {
    const count = core.written(this._number, link.number);
    if (count < 0) throw new _Unknown("missing_link", this._number, link.number);
    return count;
  }
  /** Whether a link names this thing, without reading the other targets. */
  linksTo<B extends Thing>(link: Link<Thing, B>, other: B): boolean {
    const answer = core.links_to(this._number, link.number, other._number);
    if (answer < 0) throw new _Unknown("missing_link", this._number, link.number);
    return answer !== 0;
  }
  /** Check for supplied values or forward lists, including empty lists, without following their ids. */
  knows(...properties: (keyof this)[]): boolean {
    try {
      for (const name of properties) {
        const link = Reflect.get(this.constructor, name) as Link<Thing, Thing> | undefined;
        if (name === (this.constructor as typeof Thing)._drawing?.[0]) {
          if (core.drawing_state(this._number, -1) < 0) return false;
        } else if (link?.minimum !== undefined) {
          if (core.written(this._number, link.number) < 0) return false;
        } else {
          void this[name];
        }
      }
      return true;
    } catch (why) {
      if (why instanceof _Unknown) return false;
      throw why;
    }
  }
}

/** A plan is present, regardless of the heights. No gap for omission or null. */
export function isDrawn(thing: Thing): boolean {
  return core.drawing_state(thing._number, -1) === 1;
}

function drawingDistance(value: number): Length {
  if (Number.isNaN(value)) throw new _Unknown("as_said", core.why());
  return new Length(value);
}

class Located extends Thing {
  /** Minimum plan distance. Areas include their interiors. */
  distanceTo(other: Ground | Thing): Length {
    if (other instanceof Ground) return other.distanceTo(this);
    return drawingDistance(core.thing_distance(this._number, other._number));
  }
}

/** A thing at one position. */
export class Point extends Located {
  place(): Place {
    return new Place(core.place_on(this._number, 0));
  }
}

function drawn(thing: Thing): Place[] {
  const length = core.position_count(thing._number);
  return Array.from({ length }, (_, at) => new Place(core.place_on(thing._number, at)));
}

/** A thing with two positions or more, in the order in which they were drawn. */
export class Line extends Located {
  start(): Place {
    return new Place(core.place_on(this._number, 0));
  }
  end(): Place {
    return new Place(core.place_on(this._number, -1));
  }
  /** Every drawn position. */
  places(): Place[] {
    return drawn(this);
  }
  /** Along the line, seen from above. */
  length(): Length {
    return new Length(core.line_length(this._number));
  }
  /** Its nearest place, seen from above, also between two drawn positions. */
  nearest(place: Place): Place {
    const found = core.line_nearest(this._number, place._number);
    if (found < 0) throw new _Unknown("too_short", this._number);
    return new Place(found);
  }
}

/** A thing with a border: three positions or more, the first of which closes it. */
export class Area extends Located {
  /** Its corners: every drawn position. The last one is joined to the first. */
  places(): Place[] {
    return drawn(this);
  }
  /** Whether a place lies in it. Its border belongs to it. */
  holds(place: Place): boolean {
    return core.area_holds(this._number, place._number) === 1;
  }
  /** Its size, seen from above. */
  squareMeters(): number {
    return core.area_size(this._number);
  }
}

/** The class of a kind. */
export interface Kind<T extends Thing = Thing> {
  new (number: number): T;
  readonly _drawing: readonly [string,string] | null;
  readonly _table: string;
  readonly _kinds: readonly number[];
  readonly _names: Readonly<Record<string, string>>;
  /** Only for the type checker: what an example can say. */
  readonly _values: object;
}

/** A property that leads from one kind to another. */
export interface Link<A extends Thing, B extends Thing> {
  /** Present only on forward lists. */
  readonly minimum?: number;
  readonly number: number;
  readonly name: string;
  readonly from: Kind<A>;
  to(): Kind<B>;
}

/** One source per forward entry, including repeats. Give a reverse link
 * such as Post.carries. Order is concrete kind number, live row, list entry. */
export function incoming<A extends Thing, B extends Thing>(thing: A, link: Link<A, B>): B[] {
  const list = core.incoming(thing._number, link.number);
  if (list < 0) throw new _Unknown("missing_link", thing._number, link.number);
  return _all(_kind(link.to()), false)(list);
}

// What the printed kinds read properties with.

export function _number<T>(thing: Thing, property: number, make: (count: number) => T): T | null {
  const count = core.number_of(thing._number, property);
  if (Number.isNaN(count)) throw new _Unknown("missing_value", thing._number, property);
  return count === Infinity ? null : make(count);
}

/** Only the Node reference interpreter needs a copy of the text. */
export function _freeText(thing: Thing, property: number): string | null {
  const found = core.text_of(thing._number, property);
  if (found === -1) throw new _Unknown("missing_value", thing._number, property);
  return found === -2 ? null : core.text(found);
}

/** `first`: where these texts begin in the list of all texts of the schema. */
export function _text<T extends string>(thing: Thing, property: number, first: number, texts: readonly T[]): T | null {
  const found = core.text_of(thing._number, property);
  if (found === -1) throw new _Unknown("missing_value", thing._number, property);
  if (found === -2) return null;
  const at = texts.findIndex((_, at) => core.text_number(first + at) === found);
  if (at < 0) throw new Error("the core takes only these texts");
  return texts[at]!;
}

function target<T extends Thing>(thing: Thing, property: number, kind: Kind<T>, at: number): T {
  const other = core.link_at(thing._number, property, at);
  if (!kind._kinds.includes(core.kind(other))) throw new _Unknown("missing_thing", other);
  return new kind(other);
}

export function _one<T extends Thing>(thing: Thing, property: number, kind: Kind<T>): T | null {
  const count = core.link_count(thing._number, property);
  if (count < 0) throw new _Unknown("missing_link", thing._number, property);
  return count === 0 ? null : target(thing, property, kind, 0);
}

export function _several<T extends Thing>(thing: Thing, property: number, kind: Kind<T>, atLeast: number): T[] {
  const length = core.link_count(thing._number, property);
  if (length < atLeast) throw new _Unknown("missing_link", thing._number, property);
  return Array.from({ length }, (_, at) => target(thing, property, kind, at));
}

/** A property that may not be empty. */
export function _there<T>(found: T | null, reason: Reason, thing: Thing, property: number): T {
  if (found === null) throw new _Unknown(reason, thing._number, property);
  return found;
}

// Measurements in modules of their own: `contract.md` has what the numbers mean.

type Passed = Quantity<string, never> | number | boolean | Thing | Place;

/** Also a rule that catches everything does not go on after this. */
const fault = (text: string): never => core.fault(new TypeError(text));

function passed(value: Passed): number {
  if (value instanceof Thing || value instanceof Place) return value._number;
  // `Number(null)` is 0.
  const isCount = value instanceof Quantity || typeof value === "number" || typeof value === "boolean";
  const count = isCount ? Number(value) : NaN;
  return Number.isFinite(count) ? count : fault(`a measurement cannot take ${value}`);
}

function passedList(all: readonly Passed[]): number {
  const list = core.list_new();
  for (const one of all) core.list_add(list, passed(one));
  return list;
}

/** Nothing but what means something, as a finite number or that of a thing. */
function sound(raw: number, isWide: boolean): number {
  // In a list there can be one beyond 32 bits.
  if (isWide ? Number.isFinite(raw) : (raw | 0) === raw && raw >= 0) return raw;
  return fault(`a measurement gave ${raw}, which means nothing`);
}

/** Where a schema says "whole number". */
export function _whole(count: number): number {
  if (Number.isSafeInteger(count)) return count;
  return fault(`a measurement takes or gives a whole number, and not ${count}`);
}

/** Where a schema says "yes or no". */
export function _yes(raw: number): boolean {
  if (raw > 1) return fault(`a measurement gave ${raw} for yes or no`);
  return raw === 1;
}

/** Where a schema names one of its kinds. The numbers of all kinds look the same. */
export const _kind = <T extends Thing>(kind: Kind<T>) => (raw: number): T => {
  if (kind._kinds.includes(core.kind(raw))) return new kind(raw);
  return fault(`a measurement gave a thing that is no ${kind._table}`);
};

/** From here on a number is a line that a measurement made. It is gone at the next judgement. */
const MADE = 2 ** 30;

/** Where a schema says `Line` or `Thing`, which can be such a line too. */
export const _any = <T extends Thing>(kind: new (number: number) => T) => (raw: number): T => {
  if (raw < MADE || core.position_count(raw) > 1) return new kind(raw);
  return fault("a measurement gave a line that is gone");
};

/** Everything in a list. */
export const _all = <T>(make: (raw: number) => T, isWide: boolean) => (list: number): T[] => {
  const length = core.list_count(list);
  if (length < 0) return fault("a measurement gave the number of no list");
  return Array.from({ length }, (_, at) => make(sound(core.list_at(list, at), isWide)));
};

type Given = readonly (Passed | readonly Passed[])[];

function asked(name: string, types: string, given: Given): number {
  const all = given.map((one) => (Array.isArray(one) ? passedList(one) : passed(one as Passed)));
  // Nobody should get the reason of something that went wrong before.
  core.why();
  const raw = core.measure(name, ...all);
  if (isWide(types) ? !Number.isNaN(raw) : raw !== -1) return raw;
  const why = core.why();
  if (why < 0) return fault(`${name.split(".")[1]} gave no value, and did not say why`);
  throw new _Unknown("as_said", why);
}

const isWide = (types: string) => types.endsWith("d");

/** Ask a measurement. `name`: the module that has it, and its own there. `types`: i or d for each number that it takes, and after the line for what it gives. */
export const _measured = <T>(name: string, types: string, given: Given, make: (raw: number) => T): T =>
  make(sound(asked(name, types, given), isWide(types)));

/** The same if there can be none. */
export function _measuredOrNone<T>(name: string, types: string, given: Given, make: (raw: number) => T): T | null {
  const raw = asked(name, types, given);
  return raw === (isWide(types) ? Infinity : -2) ? null : make(sound(raw, isWide(types)));
}

/**
 * Everything of a kind that is so near to a place or a thing, seen from above, the nearest first. Between two that are as
 * near, the lower id decides. A thing does not find itself, but a place finds the thing that it is on. What lies in an
 * area is not away from it at all. The rule has to say how far it looks, with `reach`, or it stops here.
 * Unlocated neighbours allow findings but turn a pass into a gap. See nearDrawn.
 * That counts from what is judged: from a thing that a link leads to, less is left, and beyond it there is no verdict.
 */
export function near<T extends Thing>(kind: Kind<T>, to: Place | Thing, within: Length): T[] {
  return neighboursOf(kind, to, within, "all")!;
}

/** Count only drawn neighbours. The centre and survey coverage are still required. */
export function nearDrawn<T extends Thing>(kind: Kind<T>, to: Place | Thing, within: Length): T[] {
  return neighboursOf(kind, to, within, "drawn")!;
}

/** Like near, but outside the survey return null and keep a gap unless the rule gives { value, soFar: true }. */
export function nearIfCovered<T extends Thing>(kind: Kind<T>, to: Place | Thing, within: Length): T[] | null {
  return neighboursOf(kind, to, within, "covered");
}

function neighboursOf<T extends Thing>(kind: Kind<T>, to: Place | Thing, within: Length, mode: "all" | "covered" | "drawn"): T[] | null {
  if (!kind._kinds.length) return fault("near finds a kind of the schema");
  if (!(within instanceof Length)) return fault(`near takes a length, and not ${within}`);
  const kinds = passedList(kind._kinds);
  const number = passed(to);
  core.why();
  const find = to instanceof Place
    ? (mode === "drawn" ? core.near_place_drawn : mode === "covered" ? core.near_place_if_covered : core.near_place)
    : (mode === "drawn" ? core.near_thing_drawn : mode === "covered" ? core.near_thing_if_covered : core.near_thing);
  const found = find(number, kinds, passed(within));
  if (found === -2) return null;
  if (found >= 0) {
    const make = _kind(kind);
    function* neighbours() {
      for (let at = 0; ; at++) {
        const item = core.list_at(found, at);
        if (Number.isNaN(item)) return;
        yield make(item);
      }
    }
    // Iteration can stop at the nearest. Array operations ask for the full list.
    let all: T[] | undefined;
    return new Proxy<T[]>([], {
      get(_, key) {
        if (key === Symbol.iterator) return neighbours;
        all ??= _all(make, false)(found);
        const member = Reflect.get(all, key, all);
        return typeof member === "function" ? member.bind(all) : member;
      },
    });
  }
  const why = core.why();
  if (why < 0) return fault(`near needs a place from this judgement to search ${within.count("mm")} mm`);
  throw new _Unknown("as_said", why);
}

// What a rule says about itself.

export type Value = Quantity<string, never> | number;

/** What a measured value is compared with. The number stands in the file beside the rule, `swing_room.toml` for `swing_room.ts`, with how bad it is to break it. */
export interface Limit<T extends Value> {
  readonly name: string;
  /** The class of the quantity. Nothing for a whole number. */
  readonly of?: Of<T>;
  readonly stricter: 1 | -1;
  readonly upper?: string;
  readonly break_at?: boolean;
  /** Compare the full reading, or round to the unit in the name. */
  readonly exact?: boolean;
}
type Of<T> = new (count: number) => T;
type Comparison = { exact: boolean };

function comparison(options?: Comparison): Partial<Comparison> {
  if (!options) return {};
  if (typeof options.exact !== "boolean") throw new Error("Give exact as true or false");
  return { exact: options.exact };
}

/** The largest allowed value: `atMost("max_gap_mm", Length)`, or `atMost("max_frames")` for a whole number. The name ends in its unit. */
export function atMost(name: string, of?: undefined, options?: Comparison): Limit<number>;
export function atMost<T extends Quantity<string, never>>(name: string, of: Of<T>, options?: Comparison): Limit<T>;
export function atMost(name: string, of?: Of<Value>, options?: Comparison): Limit<Value> {
  return { name, ...comparison(options), stricter: 1, ...(of && { of }) };
}

/** The smallest allowed value. */
export function atLeast(name: string, of?: undefined, options?: Comparison): Limit<number>;
export function atLeast<T extends Quantity<string, never>>(name: string, of: Of<T>, options?: Comparison): Limit<T>;
export function atLeast(name: string, of?: Of<Value>, options?: Comparison): Limit<Value> {
  return { name, ...comparison(options), stricter: -1, ...(of && { of }) };
}

/** The measurement must be below this value. Equality fails. */
export function below(name: string, of?: undefined, options?: Comparison): Limit<number>;
export function below<T extends Quantity<string, never>>(name: string, of: Of<T>, options?: Comparison): Limit<T>;
export function below(name: string, of?: Of<Value>, options?: Comparison): Limit<Value> {
  return { name, ...comparison(options), stricter: 1, break_at: true, ...(of && { of }) };
}

/** The measurement must be above this value. Equality fails. */
export function above(name: string, of?: undefined, options?: Comparison): Limit<number>;
export function above<T extends Quantity<string, never>>(name: string, of: Of<T>, options?: Comparison): Limit<T>;
export function above(name: string, of?: Of<Value>, options?: Comparison): Limit<Value> {
  return { name, ...comparison(options), stricter: -1, break_at: true, ...(of && { of }) };
}

/** Fail strictly between the named ends, both in the same unit. */
export function band(name: string, upper: string, of?: undefined, options?: Comparison): Limit<number>;
export function band<T extends Quantity<string, never>>(name: string, upper: string, of: Of<T>, options?: Comparison): Limit<T>;
export function band(name: string, upper: string, of?: Of<Value>, options?: Comparison): Limit<Value> {
  return { name, ...comparison(options), upper, stricter: 1, ...(of && { of }) };
}

type NamedNumber = Omit<Limit<Value>, "stricter"> & { readonly stricter: 0 | 1 | -1 };

/** A number the rule reads while measuring. */
export function input(name: string, of?: Of<Value>): NamedNumber {
  return { name, stricter: 0, ...(of && { of }) };
}

// Only the reference interpreter needs this. Compiled code uses checked slots.
const active: (readonly NamedNumber[])[] = [];
function slot(name: string, of: unknown, reading: boolean): number {
  const numbers = active.at(-1) ?? [];
  const index = numbers.findIndex((n) => n.name === name);
  const n = numbers[index];
  if (!n) throw new Error(`no number named ${name}. Declare it in numbers`);
  if (n.of !== of || (n.stricter !== 0) !== reading) throw new Error(`wrong type or use of ${name}`);
  return index;
}

export function setting(name: string): number;
export function setting<T extends Quantity<string, never>>(name: string, of: Of<T>): T;
export function setting(name: string, of?: Of<Value>): Value {
  const value = core.rule_input(slot(name, of, false));
  return of ? new of(value) : value;
}

export function also(name: string, value: Value): void {
  const count = typeof value === "number";
  const index = slot(name, count ? undefined : value.constructor, true);
  const base = Number(value);
  if (!Number.isFinite(base)) throw new Error(`Supply a finite number for the additional reading ${name}`);
  if (count && !Number.isInteger(base)) throw new Error(`Supply a whole number for the additional reading ${name}`);
  if (core.rule_also(index, base) < 0) throw new Error(`repeated measurement for ${name}`);
}

/** What a rule measured. The engine compares it with the limit. */
export interface Measured<T extends Value> {
  readonly value: T;
  /** A lower bound from completed searches after nearIfCovered returned null. */
  readonly soFar?: true;
  readonly lowerBound?: readonly [BoundReason, Thing];
  readonly upperBound?: readonly [BoundReason, Thing];
  /** The default uses the first subject’s first position, or no pin if no kind in the key declares geometry. */
  readonly at?: Ground;
  /** Other places that a finding shows. Their names stand in `shows` of the rule. */
  readonly show?: Readonly<Record<string, Ground>>;
}

type BoundReason = Exclude<Reason, "not_in_data" | "beyond_reach">;

function sendBound(one: Measured<Value>): void {
  if (one.soFar) {
    if (one.lowerBound || one.upperBound || core.search_bound() < 0) {
      throw new TypeError("soFar needs an uncovered search and no other bound");
    }
    return;
  }
  const bound = one.lowerBound ?? one.upperBound;
  if (!bound) return;
  if ((one.lowerBound && one.upperBound) ||
      core.rule_bound(one.lowerBound ? 1 : -1, REASONS.indexOf(bound[0]), bound[1]._number) < 0) {
    throw new TypeError("give one bound on a measurement");
  }
}

/** A callback keeps an unknown read on this partner. To judge the
 * same partner twice, give distinct places on the first thing. Finish with null. */
export function emit<T extends Value>(other: Thing, measured: () => Measured<T>, along?: Ground): void;
export function emit<T extends Value>(other: Thing, measured: Measured<T>): void;
export function emit<T extends Value>(other: Thing, measured: Measured<T> | (() => Measured<T>), along?: Ground): void {
  let target = other._number;
  if (typeof measured === "function") {
    if (core.emit_begin(target, along?._number ?? -1) < 0) throw new TypeError("invalid emission");
    target = -1;
    try {
      measured = measured();
    } catch (why) {
      if (!(why instanceof _Unknown)) throw why;
      if (core.emit_gap(...why.numbers) < 0) throw new TypeError("invalid emission gap");
      return;
    }
  }
  sendBound(measured);
  if (core.emit(target, Number(measured.value), measured.at?._number ?? -1) < 0) {
    throw new TypeError("invalid or repeated measurement in emit");
  }
  for (const [name, place] of Object.entries(measured.show ?? {})) {
    if (core.emit_show(core.label(name), place._number) < 0) {
      throw new TypeError(`invalid shown place in emit: ${name}`);
    }
  }
}

/** A value with optional places. Return `null` after emissions or when there is nothing to measure. */
export type Judged<T extends Value> = T | Measured<T> | null;

/** Take the square root. A negative argument gives an arithmetic gap on this thing. */
export function squareRoot(value: number, thing: Thing): number {
  if (value < 0) throw noVerdictOn("arithmetic", thing);
  return Math.sqrt(value);
}

/** Take the natural logarithm. A nonpositive argument gives an arithmetic gap on this thing. */
export function logarithm(value: number, thing: Thing): number {
  if (value <= 0) throw noVerdictOn("arithmetic", thing);
  return Math.log(value);
}

interface Said<T extends Value> {
  readonly id: string;
  readonly version: number;
  readonly limit: Limit<T>;
  readonly numbers?: readonly NamedNumber[];
  readonly shows?: readonly string[];
  /** How far it looks with `near`. Whoever judges only a part of a map needs that much around it. */
  readonly reach?: Length;
  /** Largest limit supported by the walk. */
  readonly horizon?: NoInfer<T>;
  readonly examples: readonly Example[];
}
interface OnThing<T extends Value, A extends Thing> extends Said<T> {
  readonly each: Kind<A>;
  judge(thing: A): Judged<NoInfer<T>>;
}
interface OnLink<T extends Value, A extends Thing, B extends Thing> extends Said<T> {
  readonly each: Link<A, B>;
  judge(from: A, to: B): Judged<NoInfer<T>>;
}
export type Rule = OnThing<Value, Thing> | OnLink<Value, Thing, Thing>;

/** A rule on each thing of a kind, or on each link of a property. Its meaning is the text at the top of its file. */
export function rule<T extends Value, A extends Thing, B extends Thing>(said: OnLink<T, A, B>): Rule;
export function rule<T extends Value, A extends Thing>(said: OnThing<T, A>): Rule;
export function rule(said: unknown): Rule {
  const declaration = said as Rule;

  return { ...declaration, judge(...things: Thing[]) {
    judged.push(things[0]!);
    active.push(declaration.numbers ?? []);
    try {
      const result = (declaration.judge as (...args: Thing[]) => Judged<Value>)(...things);
      if (result && typeof result === "object" && "value" in result) sendBound(result);
      return result;
    } finally {
      judged.pop();
      active.pop();
    }
  } };
}

// Examples.

export type Position = readonly [east: number, north: number];

export interface Drawn {
  readonly kind: Kind;
  readonly id: string;
  readonly values: object;
}

/** A thing of an example, with its positions in meters east and north. What it does not say is not known. */
export function draw<K extends Kind>(
  kind: K, id: string, at: readonly Position[], values: K["_values"] = {}, heights?: readonly Length[],
): Drawn {
  if (!at.length) return { kind, id, values };
  const [name, shape] = kind._drawing!;
  if (heights && heights.length !== at.length) throw new Error("one height per vertex");
  const path = shape === "point" ? at[0] : shape === "polygon" ? { shell: at }
    : heights || shape === "line_maybe_z" ? at.map(([x,y],i)=>[x,y,heights?.[i]?._given ?? plain(heights?.[i] ?? null)]) : at;
  return { kind, id, values: { ...values, [name]: path } };
}

export interface Expected {
  readonly on: string;
  readonly limit?: string;
  readonly tolerance?: Value;
  readonly value?: Value;
  readonly at?: Position | null;
  readonly shown?: Readonly<Record<string, Position>>;
  readonly reason?: Reason | "schema";
}

export interface Example {
  readonly name: string;
  readonly things: readonly Drawn[];
  readonly expect: readonly Expected[];
  readonly north_up?: true;
}

/** A small map and its expected findings and gaps. An empty list also allows skips. */
export const example = (name: string, things: readonly Drawn[], ...expect: Expected[]): Example => ({ name, things, expect });

/** An example is judged at several places on the Earth, and turned there. This one is not, for a rule that compares with north. */
export const northUp = (example: Example): Example => ({ ...example, north_up: true });

/** A finding or a gap. Keep one type so an inferred list can contain both. */
export interface ExampleCheck extends Expected {
  /** Allow variation in the expected reading only. The verdict must still match. */
  within(tolerance: Quantity<string, never>): ExampleCheck;
}

function expected(data: Expected): ExampleCheck {
  return {
    ...data,
    within(tolerance) {
      if (data.reason !== undefined) throw new Error("A gap has no reading to compare");
      return expected({ ...data, tolerance });
    },
  };
}

/** Omit the pin to require no place. Give pins and shown places in metres east and north. */
export const fails = (on: string, value: Value, at: Position | null = null, shown: Readonly<Record<string, Position>> = {}, limit?: string): ExampleCheck =>
  expected({ on, value, at, shown, ...(limit && { limit }) });

/** No verdict on this thing, and why. */
export const noVerdict = (on: string, reason: Reason | "schema"): ExampleCheck => expected({ on, reason });

// What a module says of its rule: `contract.md`.

const [FORMAT, WORDS_OF_CORE] = [4, 3];

function plain(value: unknown): unknown {
  if (!(value instanceof Quantity)) return value;
  const units = unitsOf(value);
  return { count: value.base, unit: Object.keys(units).find((unit) => units[unit] === 1), of: value.constructor.name };
}

/** What `said.mjs` knows about the files. */
interface Files {
  /** The digest that the printed kinds have. */
  readonly schema: string;
  /** The same for what its measurements take and give. */
  readonly declared: string;
  readonly words: Readonly<Record<string, string>>;
  /** At the top of the rule. */
  readonly text: string;
}

/** What the rule says about itself, as plain data. */
export function _said(rule: Rule, about: Files) {
  const link = "from" in rule.each ? rule.each : null;
  const from = link ? link.from : (rule.each as Kind);
  const { id, version, limit, examples, reach } = rule;
  const named = (values: object, ...kinds: Kind[]) =>
    Object.fromEntries(
      Object.entries(values).map(([name, value]) => [kinds.find((kind) => kind._names[name])?._names[name] ?? name, plain(value)]),
    );
  return {
    format: FORMAT,
    words_of_core: WORDS_OF_CORE,
    schema: about.schema,
    declared: about.declared,
    words: about.words,
    labels: rule.shows ?? [],
    rule: {
      id,
      version,
      text: about.text,
      kind: from._table,
      link: link?.name ?? null,
      limit: { ...limit, of: limit.of?.name ?? null },
      numbers: (rule.numbers ?? []).map((n) => ({ ...n, of: n.of?.name ?? null })),
      ...(reach && { reach: plain(reach) }),
      ...(rule.horizon !== undefined && { horizon: plain(rule.horizon) }),
    },
    examples: examples.map(({ name, things, expect, north_up }) => ({
      name,
      ...(north_up && { north_up }),
      things: things.map(({ kind, id, values }) => ({
        kind: kind._table,
        id,
        values: named(values, kind),
      })),
      expect: expect.map((one) => ({ ...one, ...("value" in one && { value: plain(one.value) }), ...("tolerance" in one && { tolerance: plain(one.tolerance) }) })),
    })),
  };
}
type Side = Line | readonly Line[];
type WithSurvey = Line & { readonly _survey: true };
type SurveySide = WithSurvey | readonly WithSurvey[];

function side(lines: Side): number {
  const all = lines instanceof Line ? [lines] : lines;
  if (!all.every((line) => line instanceof Line)) return fault("a side takes lines");
  return passedList(all);
}

function knownProfile(raw: number, wide = false, message = "the profile is too large or from another judgement"): number {
  if (wide ? Number.isFinite(raw) : raw >= 0) return raw;
  const why = core.why();
  if (why < 0) return fault(message);
  throw new _Unknown("as_said", why);
}

function distance(length: Length): number {
  return length instanceof Length ? passed(length) : fault("a profile takes a length such as mm(850) or meters(2)");
}

/** Join places in order for this judgement. Repeat the start to close.
 * Fewer than two places stops the rule. A collapsed plan or a vertex
 * over 20 km from the start gives too_short. Heights can be missing.
 * Neither the line nor its places may centre a nearby search. */
export function lineThrough(places: readonly Place[]): WithSurvey {
  const line = core.line_new();
  let first: Place | undefined;
  let count = 0;
  for (const point of places) {
    if (!(point instanceof Place)) return fault("lineThrough takes places from this judgement");
    count = core.line_extend(line, point._number, point._number);
    if (count < 0) {
      const why = core.why();
      if (why < 0) return fault("lineThrough needs places from this judgement");
      throw new _Unknown("as_said", why);
    }
    if (!first) first = point;
  }
  if (!first || count < 2) return fault("lineThrough needs at least two places");
  if (core.line_has_extent(line) !== 1) throw new _Unknown("too_short", core.place_thing(first._number));
  return new Line(line) as WithSurvey;
}

/** Distance from each place on the left to the nearest place on the whole right. A section cuts only the left. */
export function nearestGap(left: Side, right: Side): Profile {
  return new Profile(knownProfile(core.along_open(3, side(left), side(right))));
}

/** Distance between places the same fraction of the way along two banks. Give pieces in order, in either direction. */
export function pairedGap(left: Side, right: Side): Profile {
  return new Profile(knownProfile(core.along_open(0, side(left), side(right))));
}

/** Signed height of the first bank above the second, paired as for pairedGap. */
export function heightAbove(left: SurveySide, right: SurveySide): Profile {
  return new Profile(knownProfile(core.along_open(1, side(left), side(right))));
}

/** Height above zero. Its rate of change is the signed slope. */
export function heights(line: SurveySide): Profile {
  return new Profile(knownProfile(core.along_open(2, side(line), -1)));
}

/** A stretch of a line. A missing stretch or required height ends the rule without a verdict. */
export class Profile {
  private readonly number: number;
  constructor(number: number) { this.number = number; }

  /** End height minus start height for every window of this length.
   * Use heights, heightAbove or another change. A fall is negative.
   * at and beside mark the start and end. A short stretch gives no verdict. */
  changeOver(over: Length): Profile {
    const window = distance(over);
    if (!(window > 0 && Number.isFinite(window))) {
      return fault("give a positive finite length, as in heights(line).changeOver(meters(5))");
    }
    const changed = core.along_change(this.number, window);
    const hint = "use heights(line).changeOver(meters(5)) or heightAbove on a valid height profile";
    return new Profile(knownProfile(changed, false, hint));
  }

  /** First least value, even between drawn places. */
  min(): Reading { return new Reading(knownProfile(core.along_read(this.number, 0, 0))); }
  /** First greatest value. */
  max(): Reading { return new Reading(knownProfile(core.along_read(this.number, 1, 0))); }
  /** So far from the start of this stretch. */
  at(after: Length): Reading { return new Reading(knownProfile(core.along_read(this.number, 2, distance(after)))); }
  /** Mean weighted by length. */
  mean(): Length { return new Length(knownProfile(core.along_stat(this.number, 0, 0), true)); }
  /** Greatest absolute change per unit of length. */
  maxRate(): number { return knownProfile(core.along_stat(this.number, 1, 0), true); }
  /** Fraction of the length strictly below a limit such as mm(850). */
  shareBelow(limit: Length): number { return knownProfile(core.along_stat(this.number, 2, distance(limit)), true); }
  /** Signed change per length, looking ahead except at the end. */
  rateAt(after: Length): number { return knownProfile(core.along_stat(this.number, 3, distance(after)), true); }
  length(): Length { return new Length(knownProfile(core.along_stat(this.number, 4, 0), true)); }
  /** Require the full length or give no verdict. Use upTo to accept less. */
  first(length: Length): Profile { return new Profile(knownProfile(core.along_slice(this.number, 0, distance(length), 0))); }
  /** Take this much from the start or the whole stretch if shorter. */
  upTo(length: Length): Profile { return new Profile(knownProfile(core.along_slice(this.number, 3, distance(length), 0))); }
  /** Leave out this much at both ends. */
  trim(length: Length): Profile { return new Profile(knownProfile(core.along_slice(this.number, 1, distance(length), 0))); }
  /** Between offsets from the start of this stretch. */
  between(start: Length, end: Length): Profile {
    return new Profile(knownProfile(core.along_slice(this.number, 2, distance(start), distance(end))));
  }
  /** Rises and falls in order. Smaller reversals are ignored. Only equal readings tie.
   * Give a positive finite length for `atLeast`.
   * The readings include every turning point, but a change that matches
   * the limit to the last digit can fall on either side because of
   * ordinary floating-point rounding far below a micrometer.
   */
  swings(atLeast: Length): ProfileSwing[] {
    const limit = distance(atLeast);
    if (!(limit > 0 && Number.isFinite(limit))) throw new RangeError("atLeast must be positive and finite");
    const list = knownProfile(core.along_walk(this.number));
    const count = core.list_count(list);
    const result: ProfileSwing[] = [];
    let direction = 0;
    const first = new Reading(core.list_at(list, 0));
    let low = first.value.base, high = low;
    let lowFirst = first, lowLast = first, highFirst = first, highLast = first;
    for (let i = 1; i < count; i++) {
      const here = new Reading(core.list_at(list, i));
      const value = here.value.base;
      if (direction <= 0 && value - low >= limit) {
        if (direction < 0) result.push(new ProfileSwing(highLast, lowFirst));
        direction = 1;
        highFirst = highLast = here;
        high = value;
      } else if (direction >= 0 && high - value >= limit) {
        if (direction > 0) result.push(new ProfileSwing(lowLast, highFirst));
        direction = -1;
        lowFirst = lowLast = here;
        low = value;
      } else {
        if (direction <= 0 && value <= low) {
          if (value < low) { lowFirst = here; low = value; }
          lowLast = here;
        }
        if (direction >= 0 && value >= high) {
          if (value > high) { highFirst = here; high = value; }
          highLast = here;
        }
      }
    }
    if (direction > 0) result.push(new ProfileSwing(lowLast, highFirst));
    if (direction < 0) result.push(new ProfileSwing(highLast, lowFirst));
    return result;
  }
  /** The ends, breaks and interior minima, in order. */
  readings(): Reading[] {
    return _all((n) => new Reading(n), false)(knownProfile(core.along_walk(this.number)));
  }
}

/** One value and its places. The distance after is from the original start, also on a shorter stretch. */
export class Reading {
  private readonly number: number;
  constructor(number: number) { this.number = number; }
  get value(): Length { return new Length(core.reading_length(this.number, 0)); }
  get after(): Length { return new Length(core.reading_length(this.number, 1)); }
  get at(): Place { return new Place(knownProfile(core.reading_place(this.number, 0))); }
  get beside(): Place { return new Place(knownProfile(core.reading_place(this.number, 1))); }
}


/** One signed change and its length along the first side. */
export class ProfileSwing {
  readonly change: Length;
  readonly length: Length;
  readonly start: Reading;
  readonly end: Reading;
  constructor(start: Reading, end: Reading) {
    this.start = start;
    this.end = end;
    this.change = end.value.minus(start.value);
    this.length = end.after.minus(start.after);
  }
}

const judged: Thing[] = [];

/** Copy in ascending reading then id order, keeping repeats and reading each key once.
 * A non-finite key gives an arithmetic gap on that thing. */
export function inOrder<T extends Thing>(things: readonly T[], key?: (one: T) => Value): T[] {
  const keyed = things.map(one => {
    const value = key ? key(one).valueOf() : 0;
    if (!Number.isFinite(value)) throw noVerdictOn("arithmetic", one);
    return { one, value };
  });
  keyed.sort(({ one: a, value: x }, { one: b, value: y }) => {
    if (x !== y) return x < y ? -1 : 1;
    if (a.equals(b)) return 0;
    // Only an explicit pair guard should record a skipped owner.
    if (a._number === judged.at(-1)?._number) return b.precedes(a) ? 1 : -1;
    return a.precedes(b) ? -1 : 1;
  });
  return keyed.map(item => item.one);
}

/** All other reachable things once, by hop count then id. Propagate gaps.
 * A new thing beyond steps gives cannot_measure at the frontier. */
export function reachable<T extends Thing>(start: T, neighbours: (here: T) => readonly T[], steps?: number): T[] {
  if (steps !== undefined && (!Number.isSafeInteger(steps) || steps < 0)) throw noVerdictOn("cannot_measure", start);
  const result: T[] = [];
  const seen = new Set([start._number]);
  let layer = [start];
  while (layer.length) {
    const following: T[] = [];
    for (const here of layer) {
      for (const other of neighbours(here)) {
        if (seen.has(other._number)) continue;
        if (steps === 0) throw noVerdictOn("cannot_measure", here);
        seen.add(other._number);
        following.push(other);
      }
    }
    layer = following.length > 1 ? inOrder(following) : following;
    for (const one of layer) result.push(one);
    if (steps !== undefined) steps--;
  }
  return result;
}
