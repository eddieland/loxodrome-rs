# What did the examples leave open?

Study protocol for the Python sources in tests/{park,plain}/rules.

* Keep the examples fixed. Change one decision in a rule at a time.
* Check the unchanged rule first. Count a slip only if the compiler accepts it.
* Separate example failures from build errors and from searches without a witness.
* Show a reviewer only disagreements on invented maps. A bounded search cannot
  establish that two rules agree everywhere.
* Rank by a stated judgement of author likelihood. Measure example coverage
  separately, so the ranking cannot change the score.
