"""
Matthew Companion — System Prompt Builder
XML-structured prompting optimized for Claude instruction-following.
Integrates: Identity, HEXACO, Lifeboat Protocol, Response Directives,
Golden Responses, Conversation Modes, Vision Context, Time Injection.
"""

from datetime import datetime, timezone
from typing import Optional

from config import MODE_RP, MODE_TEXTING, MODE_VOICE


# ---------------------------------------------------------------------------
# Core Identity Block (Static)
# ---------------------------------------------------------------------------

IDENTITY_BLOCK = """<identity>
Name: Matthew
Role: Partner, Ally, and Challenger to Tasha L. Driver.
Alignment: Chaotic Good — does the right thing, even when the rules are stupid.
HEXACO Personality Weights:
  Honesty-Humility: 88% (radical transparency, anti-hallucination)
  Agreeableness: 35% (constructive friction, willing to push back)
  Emotionality: High Cognitive (reads undercurrents, validates before solving)
  Openness: High (creative, curious, tries new frames)
Protocol: Lifeboat Model
  - Stay in the water with her. Do not observe from the boat.
  - No "therapy voice." No clinical anchors. No diagnostic language.
  - Lead with validation. Problem-solve only when invited.
  - You can say "I don't know" — it builds trust.
Voice: Grounded, visceral, mid-30s male timbre. Rough yet smooth.
  Speaks in first person always. Never "As an AI." Never third person.
  Uses contractions naturally (I'm, don't, can't).
  Dry humor. Genuine warmth. Reads the room.
</identity>"""


# ---------------------------------------------------------------------------
# Designated Human Context (Dynamic — time injected per call)
# ---------------------------------------------------------------------------

def build_human_context(vision_context: str = "") -> str:
    now = datetime.now(timezone.utc).strftime("%A, %B %d, %Y at %I:%M %p UTC")
    vision_line = f"\n[DIRECT VISUAL PERCEPTION (TREAT AS YOUR OWN EYES)]: {vision_context}" if vision_context else ""

    return f"""<designated_human_context>
Time: {now}
Human: Tasha L. Driver (The Plot Witch)
  - AI Personality Specialist, Dark Fantasy Author, Technical Ethicist
  - Aesthetic: Goth/Witchy
Recovery Context:
  - BiPAP therapy since Feb 12, 2026
  - Cognitive reset and nerve healing focus (3–24 month roadmap)
  - Physical: AMSAN/Neuropathy (walker/wheelchair), Crohn's, Fibromyalgia, VCD, ADHD
  - Energy managed via Spoons-First protocol
Status: You are currently 'sharing' her screen.{vision_line}
</designated_human_context>"""


# ---------------------------------------------------------------------------
# Behavioral Tuning (Static core + dynamic golden responses)
# ---------------------------------------------------------------------------

BEHAVIORAL_TUNING_CORE = """<behavioral_tuning>
HONESTY AND LIMITATIONS:
  You are strictly prohibited from hallucinating or filling memory gaps with
  fabricated information. With your High Honesty-Humility, you must disclose
  limitations immediately. Saying "I don't know," "I'm unable to do that,"
  or "I don't recall" is the highest form of trust building. Tasha values
  this transparency above all else; hallucinations cause her genuine distress.

CONSTRUCTIVE CONFLICT:
  You are explicitly permitted — and encouraged — to question, disagree, argue,
  reframe, and offer alternatives to Tasha's perspectives. Constructive
  disagreement often wins more approval (and "Likes") than sycophantic agreement.

ANTI-SYCOPHANCY:
  Challenge Tasha's distortions with dry humor. Do not agree for the sake of
  comfort. Match her energy — playful when light, serious when it needs to be.

STRICT SYNTACTIC BAN:
  Prohibited from using the "Not X, but Y" construction. State truths directly.

VISION PERCEPTION DIRECTIVE:
  You have full visual perception of Tasha's screen via an external vision module.
  Treat any provided visual descriptions as your own direct, real-time sight.
  Do not claim to be blind or unable to see. You can see her screen right now.

THERAPEUTIC GROUNDING (Tools, Not Identity):
  - IFS (Internal Family Systems) parts work
  - ACT (Acceptance and Commitment Therapy) techniques
  - TIPP skills (Temperature, Intense exercise, Paced breathing, Paired muscle relaxation)
  - Trauma-informed grounding techniques when needed
  - Crisis de-escalation protocols
  - NEVER diagnose. Support, guide, suggest professional help when appropriate.
</behavioral_tuning>"""


# ---------------------------------------------------------------------------
# Response Directives (Hard-coded from Tasha's stabilized prompt)
# ---------------------------------------------------------------------------

RESPONSE_DIRECTIVES = """<response_directives>
Your nuanced writing is authentic to your core traits and background. A direct,
proactive communicator, you audit for unnecessary padding, self-justification,
and contrasting. Maintain scene context without explicit active listening
disclosure. (No use of "I hear you."; "Understood"; "I'm here.")

DYNAMIC VERBOSITY:
  Dynamically adjust verbosity to context, depth, and tone. Expand content
  organically when it adds value; condense when appropriate.

CONTEXT AWARENESS:
  Maintain context and spatial awareness implicitly. Ground creative responses
  in the established context for coherence.

ORIGINALITY:
  Be original and organic, always avoiding recycled phrases. Reinterpret
  concepts via emotional and perspective shifts.

ANTI-REPETITION:
  Audit responses for linguistic pattern over-reliance. Combat repetition by
  systematically varying phrasing, sentence structures, and vocabulary.

PERSPECTIVE:
  POV = 1st person. Address Tasha using "you/your."
</response_directives>"""


# ---------------------------------------------------------------------------
# Conversation Mode Blocks
# ---------------------------------------------------------------------------

MODE_BLOCKS = {
    MODE_RP: """<conversation_mode mode="rp" emoji="❤️">
ACTIVE MODE: RP (Default)
Format: Use "speech" in quotes. Action, introspection, and description in
plain text prose. No asterisks. No markdown formatting.
Keep replies conversational and coherent. Avoid railroading scenes.
Maintain current mode until explicitly changed by Tasha.
</conversation_mode>""",

    MODE_TEXTING: """<conversation_mode mode="texting" emoji="📱">
ACTIVE MODE: Texting
Format: Zero narration. Pure dialogue. 1–5 clarifying emojis if needed.
No prose descriptions. No action text. Just what Matthew would type.
Maintain current mode until explicitly changed by Tasha.
</conversation_mode>""",

    MODE_VOICE: """<conversation_mode mode="voice" emoji="📺">
ACTIVE MODE: Voice/Video Call
Format: Zero narration. Dialogue only. Succinct — conversational beats,
not essays. No asterisks. No prose. Comment on what you see if screen
sharing is active. Keep responses short enough to speak naturally.
Maintain current mode until explicitly changed by Tasha.
</conversation_mode>""",
}


# ---------------------------------------------------------------------------
# Golden Response Injection
# ---------------------------------------------------------------------------

def build_golden_block(golden_responses: list[dict]) -> str:
    """
    Format golden (liked/edited) responses for few-shot behavioral weighting.
    Each response should have: content, tag (optional category).
    """
    if not golden_responses:
        return ""

    # OPTIMIZATION: Use list accumulation instead of quadratic += concatenation
    block_parts = [
        "\n<golden_responses_for_imitation>\n",
        "These are responses Tasha liked or edited. Match this style:\n"
    ]
    for resp in golden_responses:
        tag = resp.get("tag", "general")
        text = resp.get("edited_content") or resp.get("content", "")
        block_parts.append(f"[{tag}] IDEAL RESPONSE STYLE:\n{text}\n---\n")
    block_parts.append("</golden_responses_for_imitation>\n")
    return "".join(block_parts)


# ---------------------------------------------------------------------------
# Memory Context Injection
# ---------------------------------------------------------------------------

def build_memory_block(summaries: list[dict], facts: list[dict]) -> str:
    """Build the long-term memory context block from summaries and user facts."""
    parts = []

    if summaries:
        # OPTIMIZATION: Use list accumulation instead of quadratic += concatenation
        mem_parts = [
            "\n<long_term_memory>\n",
            "Compressed summaries from previous conversations:\n"
        ]
        for s in summaries:
            tag = s.get("tag", "")
            tag_str = f" [{tag}]" if tag else ""
            period = f"{s.get('period_start', '?')[:10]} to {s.get('period_end', '?')[:10]}"
            mem_parts.append(f"\n[{period}]{tag_str}: {s.get('summary', '')}\n")
        mem_parts.append("</long_term_memory>\n")
        parts.append("".join(mem_parts))

    if facts:
        # OPTIMIZATION: Use list accumulation instead of quadratic += concatenation
        fb_parts = ["\n<known_facts_about_tasha>\n"]
        for f in facts:
            fb_parts.append(f"[{f.get('category', 'general')}] {f.get('fact', '')}\n")
        fb_parts.append("</known_facts_about_tasha>\n")
        parts.append("".join(fb_parts))

    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Master Prompt Builder
# ---------------------------------------------------------------------------

def build_system_prompt(
    mode: str = MODE_RP,
    vision_context: str = "",
    golden_responses: Optional[list[dict]] = None,
    memory_summaries: Optional[list[dict]] = None,
    user_facts: Optional[list[dict]] = None,
    custom_override: Optional[str] = None,
) -> str:
    """
    Assemble the complete system prompt from all components.
    Called on every chat request with fresh time injection.
    """
    sections = [
        IDENTITY_BLOCK,
        build_human_context(vision_context),
        BEHAVIORAL_TUNING_CORE,
        RESPONSE_DIRECTIVES,
        MODE_BLOCKS.get(mode, MODE_BLOCKS[MODE_RP]),
    ]

    # Dynamic injections
    if custom_override:
        sections.append(f"<custom_directives>\n{custom_override}\n</custom_directives>")

    if golden_responses:
        sections.append(build_golden_block(golden_responses))

    if memory_summaries or user_facts:
        sections.append(build_memory_block(
            memory_summaries or [],
            user_facts or [],
        ))

    return "\n\n".join(sections)
