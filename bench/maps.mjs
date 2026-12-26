// Invented maps for the rules in tests/park. Each pair of lines shares a post.
// Another post stands near both without carrying either.
export function draw(seed, count) {
  const pick = (n) => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return Math.floor(seed * n / 2 ** 32);
  };
  const units = { net: { tested_with: "kg" }, pit: { depth: "mm" } };
  const rows = { crs: "OGC:CRS84", units, net: [], slide: [], post: [], chute: [], pit: [] };
  for (let i = 0; i < count; i++) {
    const lat = 42000000000 + Math.floor(i / 32) * 300000 + pick(5000);
    const lon = -3000000000 + (i % 32) * 2000000 + pick(5000);
    const at = (x, y) => [lon + x, lat + y];
    const age_group = ["all", "toddlers", null, undefined][pick(4)];
    const posts = [`p${i}`];
    const n = 4 << (i % 7);
    const line = Array.from({ length: n }, (_, j) => at(j * 5000, pick(1800)));
    const offset = 4000 + pick(9000);
    const other = line.map(([x, y]) => { const north = y + offset + pick(1200); return [x + pick(800), north]; });
    rows.post.push({ id: posts[0], geometry: line[0], age_group }, { id: `q${i}`, geometry: line[n / 2], age_group });
    rows.slide.push({ id: `s${i}`, geometry: line, posts, age_group, corner: null });
    rows.net.push({ id: `n${i}`, geometry: other, posts, age_group, corner: null, tested_with: pick(3000) / 10 });
    const width = 8000 + pick(30000);
    rows.pit.push({
      id: `a${i}`, depth: i % 5 ? pick(500) : null,
      geometry: { shell: [at(0, 30000), at(width, 30000), at(width, 50000), at(0, 50000)] },
    });
    rows.chute.push({
      id: `c${i}`, into: `a${i}`, is_wet: pick(2) === 0,
      geometry: [[...at(4000, 10000), i % 11 ? 2000 : null],
        [...at(4500, 25000), i % 11 ? pick(2000) : null], [...at(4000, 40000), i % 11 ? 0 : null]],
    });
  }
  const post = rows.post[0];
  const [lon, lat] = post.geometry;
  return { rows, edit: { crs: "OGC:CRS84", post: [{ ...post, geometry: [lon, lat - 50000] }] } };
}
