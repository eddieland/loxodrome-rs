// One possible typed surface. The probe uses base values in µm and mm/m.
class Length {
  readonly um: number;
  constructor(um: number) { this.um = um; }
  plus(other: Length): Length { return new Length(this.um + other.um); }
  ratio(other: Length): number {
    if (other.um === 0) throw new RangeError("arithmetic");
    return this.um / other.um;
  }
}

class Slope {
  readonly mmPerM: number;
  constructor(value: number) { this.mmPerM = value; }
}

function slope(fall: Length, run: Length): Slope {
  return new Slope(new Length(fall.um * 1000).ratio(run));
}

export function grade(fall: number, run: number): number {
  try {
    return slope(new Length(fall), new Length(run)).mmPerM;
  } catch (e) {
    if (e instanceof RangeError && e.message === "arithmetic") return NaN;
    throw e;
  }
}

export function nearest(value: number): number {
  const rounded = Math.round(Math.abs(value));
  return value < 0 && rounded !== 0 ? -rounded : rounded;
}

function mistakes(x: Length, y: Slope, z: Length | null): void {
  // @ts-expect-error Slope is not Length
  x.plus(y);
  // @ts-expect-error check for absent depth first
  x.plus(z);
}
