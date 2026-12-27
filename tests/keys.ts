/** Split before decoding. An empty target is different from no targets. */
export function readKey(key: string): [string, string[], string[], string?] {
  const [identity, station, extra] = key.split("#");
  if (extra !== undefined || (station !== undefined && !/^\d+(:-?\d+:-?\d+)?$/.test(station))) throw new Error(key);
  const parts = identity!.split("@");
  if (parts.length > 2) throw new Error(key);
  const [rule, ...judged] = parts[0]!.split("/").map(decodeURIComponent);
  const targets = parts[1]?.split("/").map(decodeURIComponent) ?? [];
  if (station === undefined) return [rule!, judged, targets];
  if (!targets.length) throw new Error(key);
  return [rule!, judged, targets, station];
}
