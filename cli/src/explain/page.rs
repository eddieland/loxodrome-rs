//! A single offline explanation, with the palette and marks of the report.

use std::fmt::Write;

use serde_json::Value;

use super::facts::{is, list};
use super::text::{PLAN_DISTANCES, amount, context, distance_label, full_readings, sections, status};
use crate::brand;
use crate::spelling::{general, html, plain, truthy};

type XY = (f64, f64);

/// The style of the page, as the Python package has it.
fn style() -> &'static str {
  let page = include_str!("../../../loxodrome/src/loxodrome/rules/explain/page.py");
  let (_, style) = page.split_once("_PAGE = \"\"\"").expect("a style in page.py");
  style.trim_end().trim_end_matches("\"\"\"")
}

/// Only escaped text and numeric drawing primitives. No external resources.
pub fn page(result: &Value) -> String {
  let style = brand::palette(true) + style();
  let hash = brand::sha256(&style);
  let (key, state) = (html(&plain(&result["key"])), html(status(result)));
  let text = result["text"].as_str().unwrap_or_default();
  let (title, more) = text.split_once("\n\n").unwrap_or((text, ""));
  let badge = match result["status"].as_str() {
    Some("pass") => "good",
    Some("finding") => "bad",
    _ => "unsure",
  };
  let mark = brand::title_mark();
  let mut out = format!(
    r#"<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src '{hash}';
base-uri 'none'; form-action 'none'; img-src data:">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{state} · {key}</title>{}<style>{style}</style></head>
<body class="{badge}"><main><div class="label">
<strong>{}{state}</strong> <code>{key}</code></div>"#,
    brand::favicon(),
    if title.is_empty() { &mark } else { "" },
  );
  if !title.is_empty() {
    let _ = write!(out, "<h1>{mark}{}</h1>", html(title));
  }
  let more = Some(more.to_owned()).filter(|more| !more.is_empty());
  for item in more.into_iter().chain(context(result)) {
    let _ = write!(out, "<p>{}</p>", html(&item));
  }
  let occurrences = list(result, "occurrences");
  for (n, a) in occurrences.iter().enumerate() {
    if occurrences.len() > 1 {
      let _ = write!(out, "<h2>Occurrence {} · {}</h2>", n + 1, html(status(a)));
    }
    let _ = write!(out, r#"<article><div class="visual">{}</div><div>"#, plan(a));
    for (heading, items) in sections(a) {
      if items.is_empty() {
        continue;
      }
      let _ = write!(out, "<section><h2>{}</h2>", html(heading));
      for item in items {
        let tag = if item.starts_with("  ") { "small" } else { "p" };
        let _ = write!(out, "<{tag}>{}</{tag}>", html(&item));
      }
      out += "</section>";
    }
    out += "</div></article>";
  }
  out + "</main></body></html>\n"
}

/// Millimetres on the plan.
fn place(p: &Value) -> XY {
  let at = |n: usize| p["xy_um"][n].as_f64().unwrap_or_default() / 1000.0;
  (at(0), at(1))
}

/// The same two ends in either order.
fn same(one: [XY; 2], other: [XY; 2]) -> bool {
  one == other || one == [other[1], other[0]]
}

fn ends(read: &Value) -> [XY; 2] {
  [place(&read["at"]), place(&read["to"])]
}

/// The label of a length, or no label at all.
fn length(read: &Value, full: bool) -> String {
  amount(&read["value"], read["unit"].as_str().unwrap_or_default(), full)
}

/// What the plan shows, before it has a scale.
struct Scene<'a> {
  things: Vec<&'a Value>,
  /// Lines that the rule made through several places.
  routes: Vec<&'a [Value]>,
  distances: Vec<&'a Value>,
  pins: Vec<&'a Value>,
  heights: Vec<&'a Value>,
  searches: Vec<&'a Value>,
}

impl<'a> Scene<'a> {
  fn of(a: &'a Value, things: Vec<&'a Value>) -> Self {
    let reads = list(a, "reads");
    let mut routes: Vec<&[Value]> = Vec::new();
    let made = reads.iter().flat_map(|read| [&read["points"], &read["other_points"]]);
    for route in std::iter::once(&a["constructed"]).chain(made) {
      let route = route.as_array().map_or(&[][..], Vec::as_slice);
      if !route.is_empty() && !routes.contains(&route) {
        routes.push(route);
      }
    }
    let paired =
      |read: &Value| is(read, &["reading_length"]) && matches!(read["field"].as_str(), Some("paired" | "nearest"));
    let mut distances: Vec<_> = reads
      .iter()
      .filter(|read| truthy(&read["at"]) && truthy(&read["to"]) && (is(read, &PLAN_DISTANCES) || paired(read)))
      .collect();
    let marked = truthy(&a["explicit"]).then_some(&a["at"]);
    let shown = a["shown"].as_object().into_iter().flatten().map(|(_, p)| p);
    let mut pins: Vec<_> = marked.into_iter().chain(shown).filter(|p| truthy(p)).collect();
    if !routes.is_empty() {
      // Keep distances along the route in the text. Drawing them again would
      // cover the very edges whose contacts the rule marks.
      let mut edges = routes.iter().flat_map(|route| route.windows(2));
      let edges: Vec<_> = edges.by_ref().map(|pair| [place(&pair[0]), place(&pair[1])]).collect();
      distances.retain(|read| !edges.iter().any(|edge| same(*edge, ends(read))));
    }
    if distances.len() > 1
      && let [one, other] = pins[..]
    {
      let marked = [place(one), place(other)];
      let matches: Vec<_> = distances
        .iter()
        .copied()
        .filter(|read| same(ends(read), marked))
        .collect();
      if matches.len() == 1 {
        distances = matches;
      }
    }
    if pins.is_empty() {
      let unknown = reads
        .iter()
        .filter(|read| truthy(&read["at"]) && read["known"] == false);
      pins = unknown.map(|read| &read["at"]).collect();
    }
    let with = |what: fn(&Value) -> bool| {
      reads
        .iter()
        .filter(move |read| truthy(&read["at"]) && what(read))
        .collect()
    };
    Self {
      things,
      routes,
      distances,
      pins,
      heights: with(|read| is(read, &["geometry_height", "vertex_height"])),
      searches: with(|read| truthy(&read["within_mm"]) && read["known"] == false),
    }
  }

  fn points(&self) -> Vec<XY> {
    let mut all: Vec<XY> = self
      .things
      .iter()
      .flat_map(|thing| list(thing, "points"))
      .map(place)
      .collect();
    all.extend(self.routes.iter().copied().flatten().map(place));
    for read in &self.searches {
      let ((x, y), radius) = (place(&read["at"]), radius(read));
      all.extend([(x - radius, y - radius), (x + radius, y + radius)]);
    }
    all.extend(self.distances.iter().flat_map(|read| ends(read)));
    all.extend(self.pins.iter().map(|pin| place(pin)));
    all
  }
}

fn radius(read: &Value) -> f64 {
  read["within_mm"].as_f64().unwrap_or_default()
}

fn path(points: impl Iterator<Item = XY>) -> String {
  let points: Vec<_> = points.map(|(u, v)| format!("{u:.3} {v:.3}")).collect();
  format!("M{}", points.join(" L"))
}

fn plan(a: &Value) -> String {
  let things: Vec<_> = list(a, "things")
    .iter()
    .filter(|thing| truthy(&thing["points"]))
    .collect();
  if things.is_empty() {
    return if truthy(&a["no_place"]) {
      String::new()
    } else {
      "<p>No accepted drawing for this key.</p>".into()
    };
  }
  let mut scene = Scene::of(a, things);
  let full = full_readings(a);
  let points = scene.points();
  let range = |of: fn(&XY) -> f64| {
    let all = points.iter().map(of);
    (
      all.clone().fold(f64::INFINITY, f64::min),
      all.fold(f64::NEG_INFINITY, f64::max),
    )
  };
  let ((left, right), (low, high)) = (range(|p| p.0), range(|p| p.1));
  let center = (f64::midpoint(right, left), f64::midpoint(high, low));
  let scale = (296.0 / (right - left).max(1.0))
    .min(156.0 / (high - low).max(1.0))
    .min(0.5);
  let xy = |p: &Value| {
    let (x, y) = place(p);
    (220.0 + (x - center.0) * scale, 145.0 - (y - center.1) * scale)
  };
  let names: Vec<_> = scene.things.iter().map(|thing| plain(&thing["id"])).collect();
  let title = format!("Local plan · {}", names.join(", "));
  let mut out = format!(
    r#"<figure><svg viewBox="0 0 440 302" role="img" class="plan"><title>{}</title><path class="north" d="M403 62V30l-7 14 7-3 7 3-7-14"/><text x="403" y="23">N</text>"#,
    html(&title)
  );
  let mut labels: Vec<(f64, f64, String)> = Vec::new();
  if truthy(&a["window"]) {
    let border = path(list(a, "window").iter().map(xy));
    let _ = write!(out, r#"<path class="coverage" d="{border}Z"/>"#);
  }
  for read in &scene.searches {
    let (x, y) = xy(&read["at"]);
    let radius = radius(read) * scale;
    let _ = write!(
      out,
      r#"<circle class="search" cx="{x:.3}" cy="{y:.3}" r="{radius:.3}"/>"#
    );
    labels.push((x, y - radius, amount(&read["within_mm"], "mm", false) + " radius"));
  }
  // The surveyed sides cover the dashes, leaving the joins visible.
  for route in &scene.routes {
    let _ = write!(out, r#"<path class="route" d="{}"/>"#, path(route.iter().map(xy)));
  }
  // Keep a point or line inside a filled area visible.
  let mut order: Vec<_> = scene.things.iter().enumerate().collect();
  order.sort_by_key(|(_, thing)| thing["shape"] != "polygon");
  for (n, thing) in order {
    let mut tone = String::from(if n == 0 { "subject" } else { "against" });
    let coords: Vec<_> = list(thing, "points").iter().map(xy).collect();
    if coords.len() > 1 {
      let mut d = path(coords.iter().copied());
      if thing["shape"] == "polygon" {
        d += " Z";
        tone += " area";
      }
      let _ = write!(out, r#"<path class="{tone}" d="{d}"/>"#);
    }
    for (u, v) in &coords {
      let _ = write!(out, r#"<circle class="{tone}" cx="{u:.3}" cy="{v:.3}" r="3"/>"#);
    }
    let name = plain(&thing["id"]);
    let short = (1..=10).contains(&name.chars().count());
    let (x, y) = coords[0];
    labels.push((x, y, if short { name } else { format!("[{}]", n + 1) }));
  }
  if let [one, other] = scene.heights[..]
    && place(&one["at"]) != place(&other["at"])
  {
    for height in [one, other] {
      let (x, y) = xy(&height["at"]);
      labels.insert(0, (x, y, height_of(height, full, "Unknown")));
    }
  }
  if scene.distances.is_empty() {
    for thing in &scene.things {
      let along = |read: &&Value| {
        is(read, &["line_length", "geometry_length"]) && truthy(&read["at"]) && read.get("id") == Some(&thing["id"])
      };
      if let Some(read) = list(a, "reads").iter().rfind(along)
        && list(thing, "points").len() == 2
      {
        let ((x, y), (u, v)) = (xy(&read["at"]), xy(&read["to"]));
        labels.push((f64::midpoint(x, u), f64::midpoint(y, v), length(read, full)));
      }
    }
  }
  let (mut below, mut beside) = (Vec::new(), Vec::new());
  for distance in &scene.distances {
    let ((x, y), (u, v)) = (xy(&distance["at"]), xy(&distance["to"]));
    if is_zero(distance) {
      let _ = write!(out, r#"<circle class="contact" cx="{x:.3}" cy="{y:.3}" r="7"/>"#);
      scene.pins.retain(|pin| place(pin) != place(&distance["at"]));
    } else {
      let _ = write!(out, r#"<path class="distance" d="M{x:.3} {y:.3}L{u:.3} {v:.3}"/>"#);
    }
    let middle = (f64::midpoint(x, u), f64::midpoint(y, v));
    labels.insert(0, (middle.0, middle.1, length(distance, full)));
    // Keep the length and the lower endpoint's name off a steep segment.
    if (y - v).abs() > (x - u).abs() {
      beside.push(middle);
      below.push(if y > v { (x, y) } else { (u, v) });
    }
  }
  let mark = if truthy(&a["at"]) { "pin" } else { "witness" };
  for pin in &scene.pins {
    let (x, y) = xy(pin);
    let _ = write!(out, r#"<circle class="{mark}" cx="{x:.3}" cy="{y:.3}" r="5"/>"#);
  }
  write_labels(&mut out, labels, &below, &beside);
  write_bar(&mut out, scale);
  let legend = scene.things.iter().enumerate();
  let legend: Vec<_> = legend
    .map(|(n, thing)| format!("[{}] {} {}", n + 1, plain(&thing["kind"]), plain(&thing["id"])))
    .collect();
  let _ = write!(out, "<figcaption>{}</figcaption>", html(&legend.join(" · ")));
  notes(&mut out, a, &scene);
  out + "</figure>"
}

fn is_zero(distance: &Value) -> bool {
  distance["value"].as_f64() == Some(0.0)
}

fn height_of(read: &Value, full: bool, unknown: &str) -> String {
  if truthy(&read["known"]) {
    amount(&read["value"], "mm", full)
  } else {
    unknown.to_owned()
  }
}

/// Move each label up or down until it is clear of those before it.
fn write_labels(out: &mut String, labels: Vec<(f64, f64, String)>, below: &[XY], beside: &[XY]) {
  let mut used: Vec<(f64, f64, f64)> = Vec::new();
  for (mut x, y, name) in labels {
    let half = 5.3 * name.chars().count() as f64 + 3.0;
    let mut steps = if below.contains(&(x, y)) {
      vec![27.0, -17.0]
    } else {
      vec![-17.0, 27.0]
    };
    if beside.contains(&(x, y)) {
      x += (half + 14.0).copysign(220.0 - x);
      steps.insert(0, 6.0);
    }
    steps.extend([-40.0, 49.0, -63.0, 71.0]);
    for step in steps {
      let (u, v) = (x.max(half + 6.0).min(430.0 - half), y + step);
      let taken = |(x, y, wide): &(f64, f64, f64)| (u - x).abs() < half + wide && (v - y).abs() < 21.0;
      if 24.0 < v && v < 256.0 && !used.iter().any(taken) {
        let _ = write!(out, r#"<text x="{u:.2}" y="{v:.2}">{}</text>"#, html(&name));
        used.push((u, v, half));
        break;
      }
    }
  }
}

fn write_bar(out: &mut String, scale: f64) {
  let power = 10f64.powi((112.0 / scale).log10().floor() as i32);
  let bar = [1.0, 2.0, 5.0]
    .map(|n| n * power)
    .into_iter()
    .filter(|bar| bar * scale <= 112.00001)
    .fold(0.0, f64::max);
  let label = if bar >= 1000.0 {
    format!("{} m", general(bar / 1000.0))
  } else {
    format!("{} mm", general(bar))
  };
  let wide = bar * scale;
  let _ = write!(
    out,
    r#"<path class="north" d="M22 277h{wide:.3} M22 271v12 M{:.3} 271v12"/><text x="{:.3}" y="283">{label}</text></svg>"#,
    22.0 + wide,
    70.0 + wide
  );
}

fn notes(out: &mut String, a: &Value, scene: &Scene) {
  if !scene.routes.is_empty() {
    *out += "<small>Dashes show the line the rule made through the places.</small>";
  }
  if let [distance] = scene.distances[..] {
    let mark = if is_zero(distance) { "Dot" } else { "Dashed segment" };
    let _ = write!(out, "<small>{mark} · {}</small>", html(&distance_label(distance)));
  } else if !scene.distances.is_empty() {
    *out += "<small>The plan shows the recorded distances. A dot marks zero distance.</small>";
  }
  if truthy(&a["window"]) {
    *out += "<small>Shading shows verified coverage. The dashed outline shows the search where recorded.</small>";
  }
  if let [one, other] = scene.heights[..]
    && place(&one["at"]) == place(&other["at"])
  {
    let said = |read: &Value| format!("{} {}", plain(&read["id"]), height_of(read, false, "unknown"));
    let both = html(&format!("{} and {}", said(one), said(other)));
    let _ = write!(out, "<small>Heights at the crossing · {both}</small>");
  }
}
