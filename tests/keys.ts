/** Split before decoding. An empty target is different from no targets. */
export function readKey(key: string): [string, string[], string[]] {
  const parts = key.split("@");
  if (parts.length > 2) throw new Error(key);
  const [rule, ...judged] = parts[0]!.split("/").map(decodeURIComponent);
  return [rule!, judged, parts[1]?.split("/").map(decodeURIComponent) ?? []];
}
