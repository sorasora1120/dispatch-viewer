# paired-control

## Principle
Every hypothesis runs its own paired control: the same configuration minus the change,
in the same array, at matched seeds. Never borrow a baseline from another experiment,
however comparable it looks.

## Why
A borrowed control is not a control. It ties the comparison to another experiment's
schedule, harness version and fate: if that recipe is superseded, the baseline is stale
on arrival. It also breaks the pairing that a paired statistical comparison depends on.
The extra compute buys a comparison that stays valid.

## Checks
- Does each hypothesis name its control: which configuration, which seeds, which array?
- Does any comparison use a number measured for another experiment? If so, re-run it as
  a paired arm.
- Did the compute budget count the control arms (about 2x the treatment arms)?
