# FactChecker — on-chain fact-check oracle on GenLayer

An Intelligent Contract that verifies a natural-language claim against a web source.
It fetches the page, asks an LLM whether the source supports the claim, and stores the verdict on-chain.

## How it works

```
check(claim, source_url)
  └─ judge():                         # non-deterministic block
       1. gl.nondet.web.render(url, mode="text")  # fetch page as readable text
       2. gl.nondet.exec_prompt(...)              # LLM -> {"verdict", "reason"}
  └─ gl.vm.run_nondet_unsafe(judge, validate)
```

**Consensus design.** Each validator runs the check independently. The `validate`
function compares only the `verdict` field (`TRUE` / `FALSE` / `UNVERIFIABLE`), not the
`reason` text, because different LLMs phrase their explanations differently but should
agree on the verdict. Comparing the full output would make consensus fail.

## Methods

| Method | Type | Description |
|---|---|---|
| `check(claim: str, source_url: str) -> int` | write | Runs the fact-check, stores the result, returns its id |
| `get(idx: int) -> dict` | view | Returns `{id, claim, source, verdict, reason}` |
| `count() -> int` | view | Number of stored checks |

Input rules: claim is 1–500 chars, source must be an `https://` URL.

## Example (GenLayer Studio, full consensus)

```
check("Bitcoin whitepaper was published in 2008", "https://en.wikipedia.org/wiki/Bitcoin")
get(0) ->
{
  "id": 0,
  "claim": "Bitcoin whitepaper was published in 2008",
  "source": "https://en.wikipedia.org/wiki/Bitcoin",
  "verdict": "TRUE",
  "reason": "The source page clearly states that the Bitcoin whitepaper was published on 31 October 2008."
}

check("Bitcoin whitepaper was published in 2015", "https://en.wikipedia.org/wiki/Bitcoin")
get(1) ->
{
  "id": 1,
  "claim": "Bitcoin whitepaper was published in 2015",
  "source": "https://en.wikipedia.org/wiki/Bitcoin",
  "verdict": "FALSE",
  "reason": "The source text explicitly states that the Bitcoin white paper was posted to a cryptography mailing list on 31 October 2008, not 2015."
}
```

Both transactions reached consensus with all validators agreeing on the verdict.

## Lessons learned

The first version sent the first 6,000 characters of raw HTML to the LLM. On Wikipedia that
is only `<head>`, CSS and scripts, so the model correctly answered `UNVERIFIABLE`.
Extracting text before truncating fixed it: first with a regex-based HTML stripper,
then (v2) with GenVM's built-in `gl.nondet.web.render(url, mode="text")`.

## Run it

1. Open [GenLayer Studio](https://studio.genlayer.com), create `fact_checker.py`, paste the code.
2. Run and Debug → Deploy (no constructor arguments).
3. Call `check`, wait for `ACCEPTED`, then call `get(0)`.

## Ideas for next versions

- Multiple sources per claim with majority voting
- Bets: two parties stake on a claim, the contract pays the winner
- Confidence threshold: return `UNVERIFIABLE` unless the source states the fact explicitly
