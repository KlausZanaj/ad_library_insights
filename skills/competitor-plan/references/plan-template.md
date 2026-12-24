# Plan template

One sheet. Replace every `{placeholder}`. The figures come from `plan_test`,
written in the language of the user.

```markdown
# Next test for {product}, {date}

## What I test

| Ad | The question it answers | First line |
|---|---|---|
| {name} | {Does ... bring more contacts than ...?} | {ready to use} |

## The ads

**{Name}**
- Text: {at most 40 words}
- Picture or first three seconds: {what is seen}
- Button and page: {button} to {page}
- Where it comes from: {ad id of the competitor, or "nobody in the group does it"}
- Weakest point, and the fix: {one line}

## How much, and when to stop

- One {sale | contact} may cost at most **{max_cost}**.
- **{ads} ads**, {per_ad} each: {budget} in all. With the making of the ads the money at risk is {at_risk}.
- Switch an ad off after **{stop}** with no result.
- Chance of closing at a loss: {loss} if the average ad breaks even, {loss_low} if it yields 30% less. Estimates, based on {the general assumptions | my own past results}.

## Before starting

- {How to verify with one real trial that the result is counted, and what to do if it is not.}

## How to read it

- **Raise** the budget of an ad while the test runs only when `read_test` gives it at least an 80% chance of staying under {max_cost}, with three results or more.
- **When the test is over,** the next {follow} go to the best ad if its expected cost is under {max_cost}. If its chance is still below 80%, raise the spend little by little and check the cost.
- **Wait** when the figures are not enough: {what is still missing}.
- **Stop** at {stop} with no result, or when the chance falls to 10%.
- Next test: {if one ad wins, what it is varied on; if none does, which other reason to buy is tried}.
```

An idea is not a copy when it keeps the mechanism (a question that names a
problem, a demonstration in the first seconds, a guarantee at the close) and
changes everything specific: words, brand, claims, numbers.
