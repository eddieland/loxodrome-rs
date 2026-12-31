//! What an expression is worth, and which ones have no meaning.

use super::{compiles, gives, gives_below, refused};

#[test]
fn whole_numbers_divide_down_as_in_python() {
  gives(&[
    ("7 // 2", "3"),
    ("n(-7) // 2", "-4"),
    ("n(7) // n(-2)", "-4"),
    ("n(-7) // n(-2)", "3"),
    ("n(6) // n(-2)", "-3"),
    ("n(-7) % 3", "2"),
    ("n(7) % n(-3)", "-2"),
    ("n(-6) % n(3)", "0"),
    ("n(1) // n(0)", "gap: arithmetic"),
    ("n(1) % n(0)", "gap: arithmetic"),
    ("n(1) // 0", "gap: arithmetic"),
    ("n(7) / 2 == 3.5", "true"),
  ]);
}

#[test]
fn a_whole_number_that_needs_more_than_64_bits_stops_the_rule() {
  let most = "9223372036854775807";
  let least = "(-9223372036854775807 - 1)";
  let cases = [
    (format!("n({most}) + n(0)"), most),
    (format!("n({most}) + n(1)"), "stops: whole"),
    (format!("n(-1) + n({least}) + n(1)"), "stops: whole"),
    (format!("n(-2) - n({most}) + n(1)"), "stops: whole"),
    (format!("n(-1) - n({most})"), "-9223372036854775808"),
    (format!("n(0) - n({least})"), "stops: whole"),
    ("n(3037000500) * n(3037000500)".into(), "stops: whole"),
    ("n(3037000499) * n(3037000499)".into(), "9223372030926249001"),
    (format!("n(-1) * n({least})"), "stops: whole"),
    (format!("n({least}) * n(-1)"), "stops: whole"),
    (format!("n({least}) * n(1)"), "-9223372036854775808"),
    (format!("n(0) * n({most})"), "0"),
    (format!("n({least}) // n(-1)"), "stops: whole"),
    (format!("n({least}) % n(-1)"), "0"),
    (format!("-n({least})"), "stops: whole"),
  ];
  gives(&cases.each_ref().map(|(case, answer)| (case.as_str(), *answer)));
}

#[test]
fn signs_in_a_row_hold_all_at_once() {
  gives(&[
    ("n(1) < n(2) < n(3)", "true"),
    ("n(1) < n(3) < n(3)", "false"),
    ("n(2) < n(1) < n(3)", "false"),
    ("n(1) <= n(1) <= n(1)", "true"),
    ("n(3) > n(2) >= n(2)", "true"),
    ("n(1) == 1.0", "true"),
    ("n(1) != 1.5", "true"),
    ("mm(1) < mm(2)", "true"),
    ("mm(2) <= mm(1)", "false"),
    ("post.load == Weight(1.5, \"kg\")", "true"),
    ("mm(1000) == meters(1)", "true"),
  ]);
}

#[test]
fn the_value_between_two_signs_is_worked_out_once() {
  let top = "def grows(seen: list[int]) -> int:\n    seen.append(1)\n    return len(seen)\n";
  gives_below(
    top,
    &[
      (
        "seen = [0]\nif 1 < grows(seen) < 3:\n    return len(seen)\nreturn 0",
        "2",
      ),
      // The second sign is not asked once the first one says no.
      (
        "seen = [0]\nif 5 < 2 < grows(seen):\n    return 0\nreturn len(seen)",
        "1",
      ),
    ],
  );
}

#[test]
fn and_and_or_stop_as_soon_as_the_answer_is_known() {
  gives(&[
    ("n(0) != 0 and 1 // n(0) == 1", "false"),
    ("n(0) == 0 or 1 // n(0) == 1", "true"),
    ("n(1) == 1 and n(2) == 2 and n(3) == 4", "false"),
    ("n(1) == 2 or n(2) == 3 or n(3) == 3", "true"),
    ("not n(1) == 1", "false"),
    ("1 if n(1) == 2 else 3", "3"),
    // Only the side that counts is worked out.
    ("1 // n(0) if n(1) == 2 else 3", "3"),
  ]);
}

#[test]
fn a_position_in_a_list_can_count_from_the_end() {
  let three = "all = [n(4), 5, 6]\nreturn ";
  let cases = [
    ("all[0]", "4"),
    ("all[n(2)]", "6"),
    ("all[-1]", "6"),
    ("all[n(-3)]", "4"),
    ("all[3]", "stops: index"),
    ("all[n(-4)]", "stops: index"),
  ];
  let cases = cases.map(|(case, answer)| (format!("{three}{case}"), answer));
  gives(&cases.each_ref().map(|(case, answer)| (case.as_str(), *answer)));
}

#[test]
fn a_part_of_a_list_ends_where_the_list_ends() {
  gives(&[
    ("sum([n(1), 2, 3, 4][1:3])", "5"),
    ("sum([n(1), 2, 3, 4][2:])", "7"),
    ("sum([n(1), 2, 3, 4][:-1])", "6"),
    ("sum([n(1), 2, 3, 4][-2:])", "7"),
    ("len([n(1), 2, 3, 4][3:1])", "0"),
    ("len([n(1), 2, 3, 4][-9:9])", "4"),
    ("[n(1), 2, 3][::-1][0]", "3"),
  ]);
}

#[test]
fn a_text_is_only_compared() {
  gives(&[
    ("post.words == \"slow down\"", "false"),
    ("post.made_of == \"wood\"", "true"),
    ("post.made_of != \"wood\"", "false"),
    ("post.made_of in (\"steel\", \"wood\")", "true"),
    ("post.made_of not in (\"steel\", \"wood\")", "false"),
    ("\"slow\" in post.words", "true"),
    ("\"fast\" not in post.words", "true"),
    ("post.words.startswith(\"slow\")", "true"),
    ("post.words.endswith(\"slow\")", "false"),
  ]);
  refused(&[
    ("a = post.words < \"a\"", "compare two texts with `part in text`"),
    ("a = post.words + \"a\"", "compare two texts with `part in text`"),
    ("a = post.made_of == \"iron\"", "these are never the same"),
  ]);
}

#[test]
fn a_quantity_keeps_its_unit() {
  gives(&[
    ("mm(300)", "300000 um"),
    ("meters(0.3)", "300000 um"),
    ("Length(3, \"cm\")", "30000 um"),
    ("Length(2, \"km\")", "2000000000 um"),
    ("Length(1, \"in\")", "25400 um"),
    ("Length(1, \"ft\")", "304800 um"),
    // Nothing is finer than one micrometre. A half goes away from zero.
    ("Length(x(0.5), \"um\")", "1 um"),
    ("Length(x(-0.5), \"um\")", "-1 um"),
    ("Length(x(0.4), \"um\")", "0 um"),
    ("Length(0.5, \"um\")", "1 um"),
    ("mm(3) + mm(4) - mm(1)", "6000 um"),
    ("mm(x(1.5)) * 2", "3000 um"),
    ("2 * mm(3)", "6000 um"),
    ("mm(3) / 2", "1500 um"),
    ("abs(mm(3) - mm(5))", "2000 um"),
    ("mm(x(1.26)).rounded(\"mm\")", "1000 um"),
    ("mm(x(1.5)).rounded(\"mm\")", "2000 um"),
    ("mm(5).count(\"cm\") == 0.5", "true"),
    ("mm(5).part_of(mm(10)) == 0.5", "true"),
    // Nothing is no part of nothing.
    ("mm(5).part_of(mm(0)) == 0.0", "true"),
    ("int(mm(x(1e300)).count(\"m\"))", "stops: whole"),
  ]);
}

#[test]
fn a_quantity_does_not_mix_with_a_number_or_with_another_one() {
  refused(&[
    ("a = mm(3) < 3", "Give the number a unit, such as mm(300)"),
    ("a = mm(3) + 3", "`+` does not work with Length and int"),
    ("a = mm(3) + post.load", "`+` does not work with Length and Weight"),
    ("a = mm(3) == post.load", "Length cannot be compared with Weight"),
    ("a = 3 - mm(3)", "`-` does not work with int and Length"),
    ("a = 3 / mm(3)", "Length"),
    ("a = mm(3) % 2", "`%` does not work with Length and int"),
    ("a = mm(3) // 2", "`//` does not work with Length and int"),
    ("a = -mm(3)", "Length has no negative. Take it from 0 of its unit"),
    ("a = Length(3, \"yd\")", "Length has no unit \"yd\""),
  ]);
}

#[test]
fn floats_and_whole_numbers_mix_only_in_sums() {
  gives(&[("n(1) + 0.5 == 1.5", "true"), ("n(3) * 0.5 == 1.5", "true")]);
  refused(&[
    ("a = 1.5 // 1", "Both have to be int. For floats write `floor(a / b)`"),
    ("a = 1.5 % 1", "`%` does not work with float and int"),
    ("a = [1, 2][1.0]", "a position in a list is int, and this is float"),
  ]);
}

#[test]
fn only_true_and_false_answer_a_question() {
  refused(&[
    (
      "if mm(3):  # here\n    pass",
      "Length is neither true nor false. Compare it with another one",
    ),
    (
      "if post:  # here\n    pass",
      "this is Post, which always counts as true",
    ),
    (
      "if post.spare:  # here\n    pass",
      "write `is not None`: Python takes no quantity as true or false",
    ),
    ("a = 1 and 2", "as a value, `and` joins only what is true or false"),
    (
      "a = post.is_wet or 3",
      "as a value, `and` joins only what is true or false",
    ),
  ]);
}

#[test]
fn what_can_be_none_is_tested_before_it_is_used() {
  gives(&[
    ("post.spare is None", "true"),
    ("post.spare is not None", "false"),
    ("post.pit is None", "true"),
    (
      "spare = post.spare\nif spare is None:\n    return 1\nreturn int(spare.count(\"g\"))",
      "1",
    ),
    (
      "spare = post.spare\nif spare is not None and spare > post.load:\n    return 1\nreturn 2",
      "2",
    ),
  ]);
  refused(&[
    (
      "a = post.spare + post.load",
      "One of them can be None: test it first with `is not None`",
    ),
    (
      "a = post.spare < post.load",
      "One of them can be None: test it first with `is not None`",
    ),
    ("a = post.pit.depth", "It can be None: test it first"),
    ("a = post.spare == None", "Test it first with `is not None`"),
    ("a = 3 is 3", "`is` compares only with None. Write `==`"),
    (
      "spare = post.spare\nif spare is not None or post.is_wet:\n    a = spare + post.load",
      "One of them can be None: test it first with `is not None`",
    ),
    (
      "spare = post.spare\nif spare is not None:\n    spare = post.spare\n    a = spare + post.load",
      "One of them can be None: test it first with `is not None`",
    ),
  ]);
}

#[test]
fn a_name_needs_a_value_on_every_way() {
  refused(&[
    (
      "if post.is_wet:\n    a = 1\nb = a",
      "`a` may have no value here. It gets one in line",
    ),
    ("b = a  # here\na = 1", "`a` gets its value only in a later line"),
    ("for i in range(3):\n    a = i\nb = a", "`a` may have no value here"),
    ("while post.is_wet:\n    a = 1\nb = a", "`a` may have no value here"),
    ("b = postt", "there is no `postt`. Did you mean `post`?"),
    ("b = Post", "`Post` is a kind of thing, and has no value itself"),
    ("b = len", "`len` has to be called"),
  ]);
  gives(&[("if post.is_wet:\n    a = 1\nelse:\n    a = 2\nreturn a", "1")]);
}

#[test]
fn a_value_that_is_not_known_ends_the_rule_with_a_gap() {
  gives(&[
    ("1 if post.lost < mm(3) else 2", "gap: missing_value"),
    ("post.knows(Post.lost)", "false"),
    ("post.knows(Post.load)", "true"),
    ("post.knows(Post.load, Post.lost)", "false"),
    ("post.knows(Post.spare)", "true"),
    // The link leads to a pit.
    ("1 if post.frame.length() < mm(1) else 2", "gap: missing_thing"),
    ("post.walk.pace", "70"),
    ("post.share == 0.25", "true"),
    ("post.is_wet", "true"),
    ("post.load.count(\"kg\") == 1.5", "true"),
  ]);
}

#[test]
fn a_property_belongs_to_its_kind() {
  refused(&[
    ("a = post.lode", "Post has no `lode`. Did you mean `load`?"),
    ("a = post.height", "Post has no `height`"),
    ("a = post.place", "It is a word: write `()` after it"),
    ("a = post.load()", "It is a property: leave out the `()`"),
    ("a = Slide.height", "`Slide.height` has a value only for one Slide"),
    ("a = post.id", "A compiled rule compares things themselves"),
    (
      "a = post.knows(Slide.height)",
      "knows needs a value, single link or forward list of this kind",
    ),
  ]);
}

#[test]
fn values_that_a_compiled_rule_does_not_have_are_refused_by_name() {
  refused(&[
    ("a = {1: 2}", "a compiled rule has no dictionaries. Use a list of pairs"),
    ("a = ()", "an empty tuple has no use here"),
    (
      "a = 1 if post.is_wet else mm(1)",
      "one value is int and the other is Length",
    ),
    (
      "a = [1, mm(1)]",
      "a list holds values of one type, and here are int and Length",
    ),
    ("a = 3[0]", "only a list has positions"),
    ("a = (1, 2)[2]", "this has 2 values"),
    ("a = (1, 2)[post.number]", "ask for a value of a tuple with a number"),
    ("a = post[::-1]", "only a list can be turned round"),
    ("a = 3[1:2]", "only a list has parts"),
  ]);
}

#[test]
fn a_type_does_not_grow_without_end() {
  let doubled = |times: usize| {
    format!(
      "a0 = (1, 1){}",
      (1..=times)
        .map(|one| format!("\na{one} = (a{0}, a{0})", one - 1))
        .collect::<String>()
    )
  };
  compiles("", &doubled(7));
  refused(&[(&doubled(8), "this has too many values in one")]);
}
