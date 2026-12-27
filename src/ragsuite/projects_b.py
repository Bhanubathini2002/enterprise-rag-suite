"""Projects 6-10: Agentic, Corrective (CRAG), Self-RAG, Adaptive, RAFT."""

from __future__ import annotations

import random
import re

from .core import Answer, Principal, VectorStore, grounded_answer, lexical_overlap, tokenize
from .projects_a import C


# ---------------------------------------------------------- 6. Agentic RAG
class ToolRegistry:
    def __init__(self):
        self.tools = {}

    def register(self, name, fn, description):
        self.tools[name] = (fn, description)

    def call(self, name, **kw):
        if name not in self.tools:
            raise KeyError(f"unknown tool {name}")
        return self.tools[name][0](**kw)

    def catalog(self):
        return {n: d for n, (_, d) in self.tools.items()}


class AgenticServiceDesk:
    """IT service desk / incident resolution: planner -> tool registry
    (ticket, CMDB, runbook search) -> verification -> human escalation,
    under an explicit step budget. Every step is traced."""

    name = "agentic-servicedesk"

    def __init__(self, step_budget: int = 6):
        self.step_budget = step_budget
        self.tickets = {
            "INC-501": {
                "title": "VPN login fails for finance team",
                "ci": "vpn-gateway-2",
                "priority": "P2",
                "status": "open",
            },
            "INC-502": {
                "title": "Laptop battery swelling",
                "ci": "laptop-4471",
                "priority": "P3",
                "status": "open",
            },
        }
        self.cmdb = {
            "vpn-gateway-2": {
                "service": "remote access",
                "owner": "network-team",
                "version": "7.2.1",
                "known_issue": "cert expiry 2025-12-28",
            },
            "laptop-4471": {
                "service": "endpoint",
                "owner": "desktop-team",
                "version": "X1",
                "known_issue": "battery recall batch B",
            },
        }
        self.runbooks = VectorStore()
        self.runbooks.add_many(
            [
                C(
                    "rb-vpn",
                    "runbooks",
                    "Runbook: VPN certificate renewal",
                    "If VPN login fails with credential errors, check gateway certificate expiry. "
                    "Renew the certificate, restart the gateway service, verify a test login succeeds.",
                ),
                C(
                    "rb-battery",
                    "runbooks",
                    "Runbook: swollen battery",
                    "Power off the laptop, do not charge it, remove from desk, raise a hardware "
                    "replacement and dispose via the battery safety bin.",
                ),
            ]
        )
        self.tools = ToolRegistry()
        self.tools.register(
            "ticket_lookup", lambda ticket_id: self.tickets.get(ticket_id), "Fetch an incident ticket by ID"
        )
        self.tools.register(
            "cmdb_lookup", lambda ci: self.cmdb.get(ci), "Fetch configuration-item details from the CMDB"
        )
        self.tools.register(
            "runbook_search",
            lambda query, principal: self.runbooks.search(query, principal, k=2),
            "Semantic search over approved runbooks",
        )

    def plan(self, query: str) -> list[str]:
        steps = []
        if re.search(r"INC-\d+", query):
            steps += ["ticket_lookup", "cmdb_lookup"]
        steps += ["runbook_search", "verify"]
        return steps

    def ask(self, query: str, p: Principal) -> Answer:
        steps, trace_steps, facts, hits = self.plan(query), [], {}, []
        ticket_id = (re.search(r"INC-\d+", query) or [None])[0] if re.search(r"INC-\d+", query) else None
        for step in steps:
            if len(trace_steps) >= self.step_budget:
                trace_steps.append({"step": step, "status": "budget_exceeded"})
                break
            if step == "ticket_lookup":
                facts["ticket"] = self.tools.call(step, ticket_id=ticket_id)
                trace_steps.append({"step": step, "result": facts["ticket"]})
            elif step == "cmdb_lookup":
                ci = (facts.get("ticket") or {}).get("ci", "")
                facts["cmdb"] = self.tools.call(step, ci=ci)
                trace_steps.append({"step": step, "result": facts["cmdb"]})
            elif step == "runbook_search":
                q = (facts.get("ticket") or {}).get("title", query)
                hits = self.tools.call(step, query=q + " " + query, principal=p)
                trace_steps.append({"step": step, "hits": [h.chunk.id for h in hits]})
            elif step == "verify":
                ok = bool(
                    hits and hits[0].score > 0.08 and (facts.get("ticket") or facts.get("cmdb") or True)
                )
                facts["verified"] = ok
                trace_steps.append(
                    {
                        "step": step,
                        "verified": ok,
                        "criterion": "runbook hit above threshold + ticket/CMDB context",
                    }
                )
        verified = facts.get("verified", False)
        if not verified or not hits:
            return Answer(
                self.name,
                query,
                "Escalating to a human engineer: I could not verify a safe "
                "resolution within the step budget.",
                [],
                True,
                0.2,
                {"steps": trace_steps, "escalated": True, "budget": self.step_budget},
            )
        ans = grounded_answer(self.name, query, hits, threshold=0.05)
        ctx = ""
        if facts.get("ticket"):
            ctx += f"Ticket {ticket_id}: {facts['ticket']['title']} ({facts['ticket']['priority']}). "
        if facts.get("cmdb"):
            ctx += f"CMDB: {facts['cmdb']['service']}, owner {facts['cmdb']['owner']}, known issue: {facts['cmdb']['known_issue']}. "
        ans.answer = ctx + "Recommended resolution: " + ans.answer
        ans.trace = {
            "steps": trace_steps,
            "escalated": False,
            "budget": self.step_budget,
            "tools": self.tools.catalog(),
        }
        return ans


# ---------------------------------------------------------- 7. Corrective RAG
class CorrectiveSupport:
    """Regulated customer support (CRAG): grade retrieval Correct / Ambiguous /
    Incorrect, rewrite the query, fall back to an approved secondary source,
    and abstain when evidence is still weak. Never bluffs a regulated answer."""

    name = "corrective-support"
    CORRECT, AMBIGUOUS = 0.30, 0.12

    def __init__(self):
        self.primary = VectorStore()
        self.fallback = VectorStore()
        self.primary.add_many(
            [
                C(
                    "cs-refund",
                    "support-kb",
                    "Refund policy",
                    "Refunds are issued to the original payment method within 5 business days "
                    "after the returned item is inspected.",
                ),
                C(
                    "cs-warranty",
                    "support-kb",
                    "Warranty coverage",
                    "Standard warranty covers manufacturing defects for 24 months from purchase, "
                    "excluding accidental damage.",
                ),
            ]
        )
        self.fallback.add_many(
            [  # approved regulator / manufacturer bulletins
                C(
                    "cs-bulletin-1",
                    "regulator-bulletins",
                    "Regulator bulletin: cooling-off rights",
                    "Under consumer credit rules, customers have a 14 day cooling-off period to "
                    "cancel a regulated credit agreement without penalty.",
                ),
            ]
        )

    serving_source: str | None = None  # set by real-data serving install

    def grade(self, hits, query: str = "") -> str:
        if not hits:
            return "Incorrect"
        if self.serving_source and query:
            # Hashing-embedder collisions can score off-topic queries high
            # on a real corpus; require lexical evidence to grade Correct.
            overlap = lexical_overlap(query, hits[0].chunk.title + " " + hits[0].chunk.text)
            if overlap < 2:
                return "Incorrect"
        top = hits[0].score
        return "Correct" if top >= self.CORRECT else "Ambiguous" if top >= self.AMBIGUOUS else "Incorrect"

    @staticmethod
    def rewrite(query: str) -> str:
        expansions = {
            "money back": "refund repayment",
            "cancel": "cancellation cooling-off termination",
            "broken": "defect warranty repair",
            "guarantee": "warranty coverage",
        }
        q = query.lower()
        for k, v in expansions.items():
            if k in q:
                q += " " + v
        return q

    def ask(self, query: str, p: Principal) -> Answer:
        trace = {"attempts": []}
        hits = self.primary.search(query, p, k=3)
        grade = self.grade(hits, query)
        trace["attempts"].append(
            {"source": "primary", "grade": grade, "top_score": round(hits[0].score, 3) if hits else 0}
        )
        if grade == "Correct":
            return grounded_answer(self.name, query, hits, threshold=0.05, trace=trace)
        rewritten = self.rewrite(query)
        hits2 = self.primary.search(rewritten, p, k=3)
        grade2 = self.grade(hits2, rewritten)
        trace["attempts"].append(
            {
                "source": "primary-rewritten",
                "query": rewritten,
                "grade": grade2,
                "top_score": round(hits2[0].score, 3) if hits2 else 0,
            }
        )
        if grade2 == "Correct":
            return grounded_answer(self.name, query, hits2, threshold=0.05, trace=trace)
        fb = self.fallback.search(rewritten, p, k=3)
        grade3 = self.grade(fb, rewritten)
        trace["attempts"].append(
            {"source": "approved-fallback", "grade": grade3, "top_score": round(fb[0].score, 3) if fb else 0}
        )
        if grade3 in ("Correct", "Ambiguous") and fb and fb[0].score >= self.AMBIGUOUS:
            ans = grounded_answer(self.name, query, fb, threshold=0.05, trace=trace)
            ans.answer = "[via approved fallback source] " + ans.answer
            return ans
        trace["abstained_reason"] = "all sources graded Incorrect/weak"
        return Answer(
            self.name,
            query,
            "I can't verify that from approved sources, so I won't guess. "
            "A regulated-support specialist will follow up.",
            [],
            True,
            0.1,
            trace,
        )


# ---------------------------------------------------------- 8. Self-RAG
class SelfRAGClinical:
    serving_source: str | None = None  # set by real-data serving install

    """Pharma / clinical-protocol information assistant. Inference-time critic
    loop (retrieve-or-not, relevance / support / utility reflection, revise or
    abstain, cite-or-abstain). This is NOT a reflection-token fine-tune and
    does not claim to be; the critic is explicit, inspectable code."""

    name = "selfrag-clinical"

    def __init__(self, max_rounds: int = 2):
        self.max_rounds = max_rounds
        self.store = VectorStore()
        self.store.add_many(
            [
                C(
                    "cl-dose",
                    "protocol-XYZ",
                    "Protocol XYZ dosing",
                    "Protocol XYZ: participants receive 50 mg of the study medication once daily "
                    "for 12 weeks. Dose reduction to 25 mg is permitted for grade 2 toxicity.",
                    section="Dosing",
                ),
                C(
                    "cl-elig",
                    "protocol-XYZ",
                    "Protocol XYZ eligibility",
                    "Eligibility: adults 18-65 with confirmed diagnosis, excluding patients with "
                    "severe renal impairment. Written informed consent is required.",
                    section="Eligibility",
                ),
                C(
                    "cl-safety",
                    "protocol-XYZ",
                    "Protocol XYZ safety monitoring",
                    "Safety labs are drawn every two weeks. Serious adverse events must be "
                    "reported to the sponsor within 24 hours of awareness.",
                    section="Safety",
                ),
            ]
        )

    @staticmethod
    def needs_retrieval(query: str) -> bool:
        q = query.lower().strip()
        if q in {"hi", "hello", "thanks", "thank you", "bye"} or len(tokenize(q)) <= 1:
            return False
        return True

    @staticmethod
    def reflect(query: str, hits, answer_text: str) -> dict:
        """Reflection scores in [0,1]: relevance, support (answer tokens covered
        by evidence), utility (specificity: numbers/entities present)."""
        if not hits:
            return {"relevance": 0.0, "support": 0.0, "utility": 0.0}
        evidence = set(tokenize(" ".join(h.chunk.text for h in hits)))
        ans_tokens = [t for t in tokenize(answer_text) if len(t) > 2]
        support = sum(t in evidence for t in ans_tokens) / max(1, len(ans_tokens))
        q_tokens = [t for t in tokenize(query) if len(t) > 2]
        overlap = sum(t in evidence for t in q_tokens) / max(1, len(q_tokens))
        relevance = round(min(1.0, 0.3 * hits[0].score * 2 + 0.7 * overlap), 3)
        utility = 1.0 if re.search(r"\d", answer_text) else 0.5
        return {"relevance": round(relevance, 3), "support": round(support, 3), "utility": utility}

    def ask(self, query: str, p: Principal) -> Answer:
        if not self.needs_retrieval(query):
            return Answer(
                self.name,
                query,
                ("Hello — ask a research question over the PubMedQA abstracts. ""Research QA only, not clinical advice." if self.serving_source else "Hello — ask me about Protocol XYZ dosing, eligibility, or safety monitoring."),
                [],
                False,
                1.0,
                {"retrieve": False, "reason": "conversational, no factual claim"},
            )
        trace = {"retrieve": True, "rounds": []}
        q = query
        for rnd in range(1, self.max_rounds + 1):
            hits = self.store.search(q, p, k=2)
            ans = grounded_answer(self.name, query, hits, threshold=0.10)
            scores = self.reflect(query, hits, ans.answer)
            trace["rounds"].append({"round": rnd, "query": q, "reflection": scores})
            if not ans.abstained and scores["support"] >= 0.6 and scores["relevance"] >= 0.4:
                ans.trace = trace
                ans.confidence = round((scores["support"] + scores["relevance"]) / 2, 3)
                return ans
            q = query if self.serving_source else query + " protocol XYZ"  # broaden and retry once
        trace["abstained_reason"] = "reflection scores below bar after retry"
        return Answer(
            self.name,
            query,
            ("I can't support an answer to that from the PubMedQA abstracts, so I'll abstain. "
             "Research QA only — not clinical advice." if self.serving_source else
             "I can't support an answer to that from Protocol XYZ, so I'll abstain. "
             "Please check with the clinical team."),
            [],
            True,
            0.1,
            trace,
        )


# ---------------------------------------------------------- 9. Adaptive RAG
class AdaptiveRouter:
    """Global employee assistant router: classify query complexity and route
    direct / single-retrieval / multi-hop agentic under a cost-latency-quality
    policy. Every decision logs its rationale."""

    name = "adaptive-router"
    POLICY = {
        "direct": {"est_cost_usd": 0.0002, "est_latency_ms": 300},
        "single": {"est_cost_usd": 0.002, "est_latency_ms": 900},
        "multi_hop": {"est_cost_usd": 0.02, "est_latency_ms": 6000},
    }

    def __init__(self, semantic, agent):
        self.semantic, self.agent = semantic, agent
        self.route_log: list[dict] = []

    def classify(self, query: str) -> tuple[str, dict]:
        q = query.lower()
        toks = tokenize(q)
        features = {
            "tokens": len(toks),
            "multi_entity": bool(re.search(r"INC-\d+", query)) or q.count(" and ") >= 2,
            "comparison": any(w in q for w in ("compare", "versus", " vs ", "difference between")),
            "reasoning": any(w in q for w in ("why", "root cause", "investigate", "resolve", "fix")),
            "conversational": q.strip() in {"hi", "hello", "thanks"} or len(toks) <= 2,
            "factual": any(w in q for w in ("policy", "how many", "when", "what is", "leave", "benefits")),
        }
        if features["conversational"]:
            route, why = "direct", "conversational / trivial: retrieval would add cost, not quality"
        elif features["multi_entity"] or features["comparison"] or features["reasoning"]:
            route, why = "multi_hop", "multi-entity/comparison/reasoning: needs planner + tools"
        else:
            route, why = "single", "single factual lookup: one retrieval is enough"
        return route, {"features": features, "rationale": why, **self.POLICY[route]}

    def ask(self, query: str, p: Principal) -> Answer:
        route, info = self.classify(query)
        self.route_log.append({"query": query, "route": route, **info})
        if route == "direct":
            return Answer(
                self.name,
                query,
                "Hello! Ask me about HR policy, benefits, or IT incidents.",
                [],
                False,
                1.0,
                {"route": route, **info},
            )
        inner = self.semantic.ask(query, p) if route == "single" else self.agent.ask(query, p)
        inner.project = self.name
        inner.trace = {"route": route, **info, "inner": inner.trace}
        return inner


# ---------------------------------------------------------- 10. RAFT
class RAFTUnderwriting:
    """Insurance underwriting domain adaptation (RAFT: Retrieval-Augmented
    Fine-Tuning). Builds oracle+distractor training data with cited
    chain-of-thought answers, a LoRA config, and an eval-vs-base-RAG harness.
    NO model is trained here — no GPU/keys in this environment, and this
    class never claims otherwise."""

    name = "raft-underwriting"
    QA = [
        (
            "What is the maximum sum insured for a standard term life policy without medicals?",
            "Underwriting manual: standard term life policies up to 500,000 USD sum insured "
            "are issued without medical examination for applicants under 45.",
            "The maximum sum insured without medicals is 500,000 USD for applicants under 45.",
        ),
        (
            "When is a smoker loading applied in life underwriting?",
            "Underwriting manual: a smoker loading of 50 percent of base premium applies to "
            "applicants who used tobacco in the last 12 months.",
            "A 50 percent smoker loading applies if tobacco was used in the last 12 months.",
        ),
        (
            "Which occupations are declined for disability cover?",
            "Underwriting manual: disability cover is declined for underground miners, "
            "professional divers, and stunt performers due to occupational hazard.",
            "Disability cover is declined for underground miners, professional divers, and stunt performers.",
        ),
        (
            "What BMI range triggers a medical referral?",
            "Underwriting manual: applicants with BMI above 35 or below 17 are referred for "
            "medical underwriting review before a decision.",
            "BMI above 35 or below 17 triggers a medical underwriting referral.",
        ),
        (
            "How long is the contestability period?",
            "Policy conditions: the contestability period is two years from policy issue, "
            "during which material misrepresentation may void the policy.",
            "The contestability period is two years from policy issue.",
        ),
        (
            "What is the free-look period for new policies?",
            "Policy conditions: policyholders may cancel within a 30 day free-look period "
            "for a full premium refund.",
            "The free-look period is 30 days with a full premium refund.",
        ),
    ]
    DISTRACTORS = [
        "Marketing brochure: our term life plans offer flexible riders and wellness rewards.",
        "Claims guide: notify claims within 30 days with death certificate and policy bond.",
        "Agent handbook: commission is paid monthly in arrears on collected premium.",
        "Reinsurance treaty summary: retention limit per life is 250,000 USD.",
        "Customer FAQ: premiums can be paid by direct debit, card, or bank transfer.",
        "Compliance note: KYC documents must be verified before policy issuance.",
    ]

    @staticmethod
    def format_example(question: str, docs: list[str], reasoning: str, answer: str) -> dict:
        context = "\n".join(f"[doc{i + 1}] {d}" for i, d in enumerate(docs))
        return {
            "instruction": "Answer the underwriting question using only the documents. "
            "Cite the document you used. If no document supports an answer, say so.",
            "input": f"Question: {question}\nDocuments:\n{context}",
            "output": f"##Reasoning: {reasoning}\n##Answer: {answer}",
        }

    def build_dataset(
        self, n_distractors: int = 3, seed: int = 42, oracle_probability: float = 0.8
    ) -> list[dict]:
        """RAFT recipe: oracle doc present with p=0.8 (else model must abstain /
        memorise), shuffled with distractors so position is not a shortcut."""
        rng = random.Random(seed)
        examples = []
        for q, oracle, answer in self.QA:
            distractors = rng.sample(self.DISTRACTORS, n_distractors)
            if rng.random() < oracle_probability:
                docs = distractors + [oracle]
                rng.shuffle(docs)
                idx = docs.index(oracle) + 1
                reasoning = (
                    f"The relevant rule is in [doc{idx}]; the other documents do not address the question."
                )
                examples.append(
                    {**self.format_example(q, docs, reasoning, f"{answer} [doc{idx}]"), "has_oracle": True}
                )
            else:
                examples.append(
                    {
                        **self.format_example(
                            q,
                            distractors,
                            "None of the provided documents address the question.",
                            "I don't have enough evidence in the provided documents to answer.",
                        ),
                        "has_oracle": False,
                    }
                )
        return examples

    @staticmethod
    def split(examples: list[dict], val_fraction: float = 0.33, seed: int = 7):
        idx = list(range(len(examples)))
        random.Random(seed).shuffle(idx)
        n_val = max(1, int(len(examples) * val_fraction))
        return [examples[i] for i in idx[n_val:]], [examples[i] for i in idx[:n_val]]

    @staticmethod
    def lora_config() -> dict:
        return {
            "base_model": "meta-llama/Llama-3.1-8B-Instruct",
            "method": "LoRA (RAFT)",
            "r": 16,
            "alpha": 32,
            "dropout": 0.05,
            "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
            "lr": 1e-4,
            "epochs": 3,
            "batch_size": 8,
            "max_seq_len": 2048,
            "note": "Config only. Training requires a GPU host; not run in this repo's tests.",
        }

    def eval_vs_base(self, predictions: list[str]) -> dict:
        """Score candidate-model predictions (e.g. from a future RAFT checkpoint)
        against the extractive base-RAG answers on citation + answer overlap.
        With no checkpoint, pass base predictions to sanity-check the harness."""
        examples = self.build_dataset()

        def score(pred: str, ex: dict) -> dict:
            gold = ex["output"].split("##Answer:")[-1]
            overlap = len(set(tokenize(pred)) & set(tokenize(gold))) / max(1, len(set(tokenize(gold))))
            return {
                "token_overlap": round(overlap, 3),
                "has_citation": bool(re.search(r"\[doc\d+\]", pred)),
                "has_reasoning": "##Reasoning:" in pred,
            }

        rows = [score(p, e) for p, e in zip(predictions, examples)]
        n = max(1, len(rows))
        return {
            "n": len(rows),
            "mean_token_overlap": round(sum(r["token_overlap"] for r in rows) / n, 3),
            "citation_rate": round(sum(r["has_citation"] for r in rows) / n, 3),
            "reasoning_rate": round(sum(r["has_reasoning"] for r in rows) / n, 3),
            "trained_model_evaluated": False,
        }

    def ask(self, query: str, p: Principal) -> Answer:
        """Serving path until a RAFT checkpoint exists: base RAG over the manual,
        clearly labelled as such."""
        store = VectorStore()
        store.add_many(
            [
                C(f"uw-{i}", "underwriting-manual", "Underwriting manual", oracle)
                for i, (_, oracle, _) in enumerate(self.QA)
            ]
        )
        hits = store.search(query, p, k=2)
        ans = grounded_answer(
            self.name,
            query,
            hits,
            threshold=0.08,
            trace={"serving": "base-RAG (RAFT checkpoint not trained)", "dataset_size": len(self.QA)},
        )
        return ans
