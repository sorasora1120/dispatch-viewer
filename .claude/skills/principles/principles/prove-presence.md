# prove-presence

## Principle
A check must measure that a thing is present. An absent signal is not evidence: an empty
result, a missing process or a silent query does not show that a state holds.

## Why
Many causes produce nothing: an unreachable service, the wrong node, suppressed stderr,
a truncated listing, a scheduler failure. A check that reads "nothing there" as a fact
reports the wrong state with confidence. In one run, a discarded scheduler error marked
healthy jobs as failed and queued duplicate runs on the same output paths.

## Checks
- When a check concludes from nothing being there, what else produces nothing?
- Does the check read an artifact the subject writes itself (a log line, a state file),
  rather than a query about the subject?
- Are error codes and stderr kept, so a failed query differs from an empty answer?
- Is the failure direction safe? A false "alive" costs one more check; a false "dead"
  can corrupt a run.
