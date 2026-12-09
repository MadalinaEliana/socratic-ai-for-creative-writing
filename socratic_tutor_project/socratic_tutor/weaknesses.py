"""Banca de slăbiciuni narative (8 tipuri) + clasele de întrebări Paul & Elder (6).

NOTĂ: lista celor 8 tipuri este propunerea mea — aliniați-o cu lista din documentul
de date/adnotare (Persoana 2). Se schimbă doar aici; restul codului citește din WEAKNESSES.
"""
from __future__ import annotations

# --- Clasele de întrebări (Paul & Elder, 2006) ---
QUESTION_CLASSES = {
    "clarification": "Ask the author to clarify or restate something in their own words.",
    "assumptions": "Probe an assumption the author makes but has not stated.",
    "evidence": "Ask what reasons or story-internal evidence support a claim.",
    "viewpoints": "Ask the author to look at the situation from another character's or the reader's viewpoint.",
    "implications": "Ask about the consequences or implications that follow from the author's choices.",
    "meta": "Ask about the question itself or the author's own process of thinking about the idea.",
}

# --- Banca de slăbiciuni ---
# classes = ordinea preferată a claselor de întrebări pentru această slăbiciune
WEAKNESSES = {
    "no_desire": {
        "label": "The character has no clear desire",
        "classes": ["clarification", "assumptions", "implications", "viewpoints", "evidence", "meta"],
    },
    "no_conflict": {
        "label": "The conflict is missing or too weak",
        "classes": ["clarification", "implications", "viewpoints", "assumptions", "evidence", "meta"],
    },
    "low_stakes": {
        "label": "The stakes are unclear or too small",
        "classes": ["implications", "clarification", "viewpoints", "assumptions", "evidence", "meta"],
    },
    "weak_motivation": {
        "label": "The character's motivation does not justify their actions",
        "classes": ["evidence", "assumptions", "viewpoints", "clarification", "implications", "meta"],
    },
    "cliche": {
        "label": "A predictable or cliché element",
        "classes": ["assumptions", "viewpoints", "meta", "clarification", "implications", "evidence"],
    },
    "convenient_coincidence": {
        "label": "Resolution by coincidence / deus ex machina",
        "classes": ["evidence", "implications", "assumptions", "viewpoints", "clarification", "meta"],
    },
    "causal_gap": {
        "label": "Leaps in the plot's causality",
        "classes": ["clarification", "evidence", "implications", "assumptions", "viewpoints", "meta"],
    },
    "inconsistent_rules": {
        "label": "The rules of the story world are inconsistent",
        "classes": ["assumptions", "implications", "evidence", "clarification", "viewpoints", "meta"],
    },
}

DEEPEN_CLASSES = ["implications", "viewpoints", "assumptions", "evidence", "meta"]

# --- Întrebări sigure (fallback) — trec garantat de regulile deterministe (testat în tests/) ---
FALLBACK_BY_WEAKNESS = {
    "no_desire": "What does your character concretely want at the beginning of the story?",
    "no_conflict": "What stands in the way of your character getting what they want?",
    "low_stakes": "What does your character stand to lose if they fail?",
    "weak_motivation": "Why does your character make this specific choice instead of another?",
    "cliche": "What part of this situation feels familiar from other stories, and what belongs only to yours?",
    "convenient_coincidence": "Through which choices of your character does the story reach this resolution?",
    "causal_gap": "What happens between these two moments so that one leads naturally to the other?",
    "inconsistent_rules": "What rules govern your story's world, and do they hold consistently throughout?",
}

FALLBACK_BY_CLASS = {
    "clarification": "What do you mean by that, in your own words?",
    "assumptions": "What are you taking for granted here without having stated it yet?",
    "evidence": "What in what you have described so far supports that?",
    "viewpoints": "How would another character in your story view this same situation?",
    "implications": "If things unfold this way, what follows for your character?",
    "meta": "What question would you ask yourself right now about your own idea?",
}

FALLBACK_BY_MODE = {
    "elicit": "What is your story idea, in one or two sentences?",
    "redirect": "The story is yours, not mine to write. In your vision, what happens next?",
    "park": "Would you like to return to your story idea and pick up where we left off?",
}
