# AI Code Trust Studies

Empirical studies of when AI-generated code can be trusted. Each study is written as a short report, with its limits,
a reflection and open directions.

> **Status:** work in progress. Studies are added as they are finished.

## Studies
| # | Study | Question | Status |
|---|---|---|---|
| 01 | Memory or Task Pressure? ([PDF](studies/01-benchmark-audit/report.pdf), [web](studies/01-benchmark-audit/README.md)) | Does a scam-URL benchmark measure model memory or task pressure? | Done, not peer reviewed |
| 02 | Does Rewording a Bug Report Reveal Wrong Tests? ([PDF](studies/02-rephrase-check/report.pdf), [web](studies/02-rephrase-check/README.md)) | Can rephrasing tell a user which of AssertFlip's accepted tests to trust? | Done, not peer reviewed |
| 03 | Model-Built References and Graphs for Car Manuals ([PDF](studies/03-car-manual-qa-proposal/report.pdf), [web](studies/03-car-manual-qa-proposal/README.md)) | Where do people still matter when LLMs build car-assistant knowledge from manuals? | Proposal from reading; no experiment run |
| 04 | Does Human Review Intent Help a Coding Agent? ([PDF](studies/04-review-intent/report.pdf), [web](studies/04-review-intent/README.md)) | Given up front, does a summary of human code review bring an agent's fix closer to what the project merged, and more than a summary of AI-agent review? | Done, not peer reviewed |
| 05 | Why a Three-File Bug Stays Unfixed ([PDF](studies/05-multihunk-team/report.pdf), [web](studies/05-multihunk-team/README.md)) | Replaying two bugs no agent in *Beyond Accuracy* (TOSEM 2026) repaired: why do some Claude Code runs repair Closure_157 and most do not? (Proposed as: do sub-agents and a class graph help?) | Done, not peer reviewed |
| 06 | Does a Coverage Check Help a Harness Find Everyone? ([PDF](studies/06-harness-coverage/report.pdf), [web](studies/06-harness-coverage/README.md)) | On LongHarness Bench's public Constraint Solving Search examples: what does a harness add, and does making the agent write and pass a check that every line is accounted for close its recall gap? | Small check (16 runs), not peer reviewed |
| 06 follow-up | What Carries Over Between Instances? From a Coverage Check to a Learned Grammar ([PDF](studies/06-harness-coverage/followup/report.pdf), [web](studies/06-harness-coverage/followup/README.md)) | Follow-up to 06 on the full Constraint Solving Search set: do plans, a critic or a learned, reusable parser solve the task fully and cheaply, and what carries over to new instances? | Done (5 steps; 46 test instances), not peer reviewed |
| 07 | Alchemy Chemistries: Is Reward a Position Marker? ([web](studies/07-alchemy-reward-check/README.md)) | In the Alchemy data used by a 2025 study of how a transformer learns latent structure: is reward a position marker on the chemistry, and can the task be answered with no reward shown? | Data check (no model run), not peer reviewed |
| 07 follow-up | Does a Small K-Node Network Learn the Withheld-Pair Task, and Do All Its Nodes Contribute? ([web](studies/07-alchemy-reward-check/followup/README.md)) | Follow-up to 07: a network of K nodes with learned soft assignment, trained on the paper's split; is 8 nodes enough, do all nodes contribute, and does it answer "unknown" only when the reward cannot be derived? | Light trial (40 CPU runs), not peer reviewed |
| 08 | Does a Network Form the Hidden Cube of Alchemy from Arbitrary Symbols? ([web](studies/08-concept-formation/README.md)) | With every symbol redrawn each episode and training on true outcomes only, scored against an exact oracle: does a spreading-activation or attention network learn the hidden cube, and does it stay unsure exactly where the oracle is? | Work in progress (light CPU trials), not peer reviewed |

## How this was built
Each study states who did what. Code is written with Claude Code under my direction. Commits written with the agent carry a `Co-Authored-By` line.

## Author
Zili Luo, MSc in Computing, Queen's University (2023) · zili.luo@queensu.ca
