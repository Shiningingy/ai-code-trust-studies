# Tag-and-gate learner: v0 design (2027-01-01)

His protocol (AUTONOMOUS_LOG entries 35-37, recorded from his words): step 0 is hard memory (tag the result to what
the model is given, no backprop); learning changes connections through gates; a local rule strengthens or weakens
links, and a gate can suppress a link however strong; randomness only when stuck ("if I can't solve this, I will try
some random methods"); a change is kept only if it breaks no known solution (regression test, "target zero broken");
the test set evolves as the model learns; later the gate control may "step out of randomness". Data: the curriculum
(CURRICULUM.md), one pass, each entry seen once.

## v0: the protocol on a readable learner
v0 tests the protocol, not a neural substrate. Its knowledge is a set of rules it finds itself; each rule can be read
back ("it speaks"). Limitation: stones and potions enter as variables, so the hidden task he named (a symbol's learned
representation becoming unified across roles) is solved by construction here; that needs v1 (cells with learned
representations). If the protocol fails on a readable learner, it will not work hidden inside a network.

- **Tag (step 0).** The entry's facts are stored as given; recall needs no learning.
- **Rules = links.** A rule is a variabilised snapshot: "premise facts => conclusion", with distinct variables bound
  to distinct symbols. Rules fire by forward chaining to a fixed point (at most 10 rounds), so derived facts can feed
  later rules. An answer with no derivation is "unknown".
- **Strength.** Each rule counts its correct and wrong uses (teacher feedback); on a conflict between two derived
  outcomes the stronger rule wins.
- **Gate.** A rule that gives a wrong answer, or that contradicts a shown fact (found without the teacher: a forward
  check of its own conclusions against the facts), is gated off, however strong it is.
- **Impasse -> random hypothesis.** A question whose answer is fixed but that the learner cannot answer is an impasse.
  The learner then draws random hypotheses from the impasse itself: a random connected set of 1-3 known facts around
  the question's symbols, variabilised with the (taught) answer as conclusion. Up to K draws.
- **Regression gate on learning.** A hypothesis is kept only if it answers the impasse, gives no wrong answer in the
  current entry, and breaks nothing in the suite: on every earlier entry, no question goes from right to wrong, no
  answer appears for a question the facts do not fix, no shown fact is contradicted.
- **Evolving suite.** Every processed entry joins the suite. Episode-specific bindings are never in it (each entry is
  a new world with new symbols), so the suite tests rules, not memorised worlds.

## Measures
- One-shot learning curve: accuracy on each new entry before it is taught, by level and question kind.
- Test sets: after each level, accuracy on all ten test levels with rules frozen (a level x level matrix: learning
  and forgetting).
- Broken count: suite questions once right, now wrong (after gate-offs).
- The rule list in readable form, compared with derive.py's rules.

## As built and reviewed (2027-01-01)
- Teacher signal: besides the true answer after the learner has answered, the teacher says whether a question is fixed
  by the facts (oracle certainty; CURRICULUM open choice 1). The learner uses it only to decide what counts as an
  impasse and, in the suite, to treat an answer to an unfixed question as broken.
- The suite check is stricter than above: a new wrong answer on a question that was unanswered also rejects.
- Known simplifications, inactive in the runs because every learned rule was sound: "stronger rule wins" only between
  two facts new in the same round; the teacher blames only the last rule of a chain; `ever_right` is set when an entry
  joins the suite, so `broken()` misses questions that became right later; a rejected candidate is banned for good;
  cached closures are not recomputed when strengths change.
- Review findings: no leak; the learned rules are sound; the final numbers equal the closure of all sound 1-3-premise
  rules, i.e. the language's ceiling; the gate was never exercised.
