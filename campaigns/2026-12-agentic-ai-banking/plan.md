# Campaign: Agentic AI in regulated banking: from pilot to production
- id: 2026-12-agentic-ai-banking · pillar focus: 1 Agentic AI architecture, 2 AI in regulated finance, 3 Data foundations · owner approved: **pending**
- goal: position the owner as the architect who gets agentic AI into production inside regulated banks, and open conversations with banking tech leaders and talent partners.
- start: **set on approval** · end: **set on approval**

> **Timing note.** Starting on the next posting day (Mon 14 Dec 2026) runs the arc into Christmas: 8 slots before 24 Dec, and the last 2 after the break. That splits the recap from the build-up and lands on low-attention days. The recommended start is **Mon 4 Jan 2027**, giving 4–15 Jan 2027. Dates are computed by campaign-engine when the owner approves (weekdays, UK bank holidays skipped).

| Day | Date | Title | Flavour | Segment | Format | Pillar | Status | Taplio draft |
|-----|------|-------|---------|---------|--------|--------|--------|--------------|
| 1 | tbc | Why most agentic AI pilots in banks stall before production | Contrarian | Banking tech leaders | text | 1 | planned | – |
| 2 | tbc | A 5-layer reference architecture for agentic AI in a bank | Architecture breakdown | Architects & engineers | carousel | 1 | planned | – |
| 3 | tbc | The knowledge base is the product: vector stores for regulated data | How-to | Data & AI practitioners | text | 3 | planned | – |
| 4 | tbc | Low-code flow builders vs code-first pipelines for agents: how to choose | Comparison | Architects & engineers | poll | 1 | planned | – |
| 5 | tbc | Model risk management meets agents: what changes and what doesn't | Framework | Risk, compliance & governance | text | 2 | planned | – |
| 6 | tbc | A lesson from 18 years of architecture that applies to AI agents | Story | Broad network | text | 4 | planned | – |
| 7 | tbc | Human-in-the-loop patterns that pass audit | How-to | Risk + tech leaders | carousel | 2 | planned | – |
| 8 | tbc | How do you know your agent is working? Evaluation and observability | Framework | Data & AI practitioners | text | 3 | planned | – |
| 9 | tbc | What agents really cost: FinOps for agentic workloads | Data take | Banking tech leaders (FinOps) | poll | 1 | planned | – |
| 10 | tbc | 10 days, 10 lessons: the pilot-to-production checklist | Carousel (recap) | Whole network + talent partners | carousel | 4 | planned | – |

**Arc check:** no adjacent repeats (7 How-to → 8 Framework → 9 Data take ✓; 3 How-to and 5 Framework are not adjacent ✓). Story ✓ (6), Carousel ✓ (2, 7, 10), Contrarian ✓ (1), How-to ✓ (3, 7), Question-led/poll ✓ (4, 9). Days 1 and 10 carry the strongest hooks ✓.

---

## Day 1: Why most agentic AI pilots in banks stall before production
- Hook A: "The agent worked in the demo. Then it met the model risk committee."
- Hook B: "Most agentic AI pilots in banks don't fail on the model. They fail on everything around it."
- Key claim: share of GenAI/agentic pilots that don't reach production in financial services → **source to find:** a primary survey (central bank or regulator AI survey, or a named analyst study with its methodology). If none is solid, drop the number and argue from patterns.
- CTA: "What stalled yours: data, risk sign-off, cost or ownership?"
- Notes / risks: no client examples; patterns only. Avoid "most" unless sourced; otherwise say "many".

## Day 2: A 5-layer reference architecture for agentic AI in a bank
- Hook A: "Five layers between an LLM and a bank's core systems. Skip one and audit will find it."
- Hook B: "Here's the reference architecture I'd draw on the whiteboard for a bank's first production agent."
- Key claim: layers (e.g. experience · orchestration/agents · tools & integration · knowledge & data · governance/observability) are the owner's framework. **Source to find:** a reference for any named standard pattern cited.
- CTA: "Save this for your next design review."
- Notes / risks: vendor-neutral boxes; no logos.

## Day 3: The knowledge base is the product: vector stores for regulated data
- Hook A: "Your agent is only as trustworthy as the documents you let it read."
- Hook B: "We spend months choosing the model and days curating the knowledge base. It should be the other way round."
- Key claim: data-retention, lineage or access-control requirements relevant to retrieval → **source to find:** the primary regulation or guidance (e.g. UK GDPR / ICO guidance, BCBS 239 principles).
- CTA: "What's in your stack: which store, and how do you handle entitlements?"
- Notes / risks: how-to steps on chunking, entitlements, freshness and lineage.

## Day 4: Low-code flow builders vs code-first pipelines for agents
- Hook A: "Low-code or code-first for your agents? Wrong question until you answer these four."
- Hook B: "I've seen both work and both fail in banks. The deciding factor is rarely the tool."
- Key claim: none required beyond the owner's criteria; any market-share claim needs a source.
- CTA: Poll: "Your agents today: Low-code builder · Code-first framework · Mix of both · Not in production yet"
- Notes / risks: **must stay vendor-neutral** and never refer to the owner's client work (CLAUDE.md §6.2).

## Day 5: Model risk management meets agents: what changes and what doesn't
- Hook A: "Your model inventory has a row for the LLM. Does it have one for the agent?"
- Hook B: "Model risk rules weren't written for agents. Most of them still apply."
- Key claim: **must cite primary sources current at time of writing:** PRA SS1/23 (model risk management principles for banks) and the EU AI Act (Regulation (EU) 2024/1689) application timeline, from the PRA website and EUR-Lex / the European Commission. Check for any update since planning.
- CTA: "Risk folks: what question do you ask first when an agent lands on your desk?"
- Notes / risks: no compliance claims about named firms; no legal advice; control language, not engineering jargon.

## Day 6: A lesson from 18 years of architecture that applies to AI agents
- Hook A / B: **written from a `content/stories/` entry only.** If there is no story yet, ask the owner for one before day 4, or swap this slot with a Lessons list.
- Key claim: none (experience).
- CTA: Reflection prompt.
- Notes / risks: fabrication veto applies; anonymise per profile.

## Day 7: Human-in-the-loop patterns that pass audit
- Hook A: "'Human in the loop' isn't a control. These five patterns are."
- Hook B: "Auditors don't ask whether a human was involved. They ask what the human saw, decided and recorded."
- Key claim: human-oversight requirements → **source to find:** EU AI Act Art. 14 (human oversight) text; any PRA/FCA statements on AI accountability (e.g. SM&CR context).
- CTA: "Save and share with your control owner."
- Notes / risks: carousel, one pattern per slide.

## Day 8: How do you know your agent is working? Evaluation and observability
- Hook A: "Your agent passed the demo. How will you know it's still right in month three?"
- Hook B: "Accuracy is the wrong first metric for an agent in a bank."
- Key claim: evaluation methods (task success, groundedness, tool-call correctness, escalation rate) → **source to find:** a primary reference for any named eval method or benchmark.
- CTA: "What's the one metric you watch daily?"
- Notes / risks: framework, not a vendor list.

## Day 9: What agents really cost: FinOps for agentic workloads
- Hook A: "The token bill is the smallest line in your agent's real cost."
- Hook B: "An agent that loops is an agent that bills."
- Key claim: cost drivers and any price per token or per call → **source to find:** current public pricing pages (dated) or a FinOps Foundation publication.
- CTA: Poll: "Your biggest agent cost surprise: Tokens · Retrieval/infra · Human review · Evaluation & monitoring"
- Notes / risks: no client cost figures; illustrative maths only, labelled as such.

## Day 10: 10 days, 10 lessons: the pilot-to-production checklist
- Hook A: "10 days, 10 lessons on getting agentic AI past pilot in a bank. Here's the checklist."
- Hook B: "If I had to put a bank's first agent into production on Monday, this is the list I'd start from."
- Key claim: recap of days 1–9 (claims inherit their sources).
- CTA: "If you're working through this in your bank, my DMs are open for a conversation."
- Notes / risks: strongest hook; carousel; drives talent-partner and leader conversations.
