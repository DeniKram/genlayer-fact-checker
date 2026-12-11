# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
FactChecker: an on-chain fact-check oracle.

Anyone submits a claim plus a source URL. The contract fetches the page,
asks an LLM whether the source supports the claim, and stores the verdict.
Validators re-run the check themselves and agree only on the verdict,
not on the reasoning text (which naturally differs between LLMs).
"""
import json
import re
import typing
from genlayer import *

VERDICTS = ("TRUE", "FALSE", "UNVERIFIABLE")
MAX_PAGE_CHARS = 12000  # trim the extracted text to keep the prompt small


def html_to_text(html: str) -> str:
    """Strip scripts, styles and tags so the LLM sees readable text, not markup."""
    html = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    text = re.sub(r"&nbsp;|&#160;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"\[\d+\]", "", text)  # wiki citation markers like [12]
    return re.sub(r"\s+", " ", text).strip()


class FactChecker(gl.Contract):
    claims: DynArray[str]
    sources: DynArray[str]
    verdicts: DynArray[str]
    reasons: DynArray[str]

    def __init__(self):
        pass

    # ---------- write ----------

    @gl.public.write
    def check(self, claim: str, source_url: str) -> int:
        if len(claim) == 0 or len(claim) > 500:
            raise Exception("claim must be 1..500 chars")
        if not source_url.startswith("https://"):
            raise Exception("source must be an https URL")

        def judge() -> dict:
            resp = gl.nondet.web.request(source_url, method="GET")
            html = resp.body.decode("utf-8", errors="ignore")
            page = html_to_text(html)[:MAX_PAGE_CHARS]
            prompt = f"""You are a strict fact-checker.
CLAIM: {claim}

SOURCE PAGE TEXT (may be truncated):
{page}

Decide using ONLY the source page:
- TRUE if the page clearly supports the claim
- FALSE if the page clearly contradicts it
- UNVERIFIABLE if the page does not settle it

Return JSON: {{"verdict": "TRUE|FALSE|UNVERIFIABLE", "reason": "<one sentence>"}}"""
            out = gl.nondet.exec_prompt(prompt, response_format="json")
            if isinstance(out, str):
                out = json.loads(out)
            v = str(out.get("verdict", "")).upper()
            if v not in VERDICTS:
                v = "UNVERIFIABLE"
            return {"verdict": v, "reason": str(out.get("reason", ""))[:300]}

        def validate(leader_result) -> bool:
            # Validator runs the same check and agrees only if verdicts match.
            if not isinstance(leader_result, gl.vm.Return):
                return False
            data = leader_result.calldata
            if not isinstance(data, dict) or data.get("verdict") not in VERDICTS:
                return False
            return judge()["verdict"] == data["verdict"]

        result = gl.vm.run_nondet_unsafe(judge, validate)

        self.claims.append(claim)
        self.sources.append(source_url)
        self.verdicts.append(result["verdict"])
        self.reasons.append(result["reason"])
        return len(self.claims) - 1

    # ---------- view ----------

    @gl.public.view
    def get(self, idx: int) -> dict[str, typing.Any]:
        if idx < 0 or idx >= len(self.claims):
            raise Exception("no such claim")
        return {
            "id": idx,
            "claim": self.claims[idx],
            "source": self.sources[idx],
            "verdict": self.verdicts[idx],
            "reason": self.reasons[idx],
        }

    @gl.public.view
    def count(self) -> int:
        return len(self.claims)
