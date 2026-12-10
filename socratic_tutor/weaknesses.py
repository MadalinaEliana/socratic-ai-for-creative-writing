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
    "no_desire": "What does your character actually want when the story starts?",
    "no_conflict": "What gets in your character's way?",
    "low_stakes": "What does your character lose if this goes wrong?",
    "weak_motivation": "Why does your character pick this, and not something else?",
    "cliche": "What makes your version different from stories you've seen before?",
    "convenient_coincidence": "How does your character make the ending happen, instead of it just happening to them?",
    "causal_gap": "What happens in between that gets us from one moment to the next?",
    "inconsistent_rules": "What are the rules of your story's world, and do they always hold?",
}

FALLBACK_BY_CLASS = {
    "clarification": "Can you say a bit more about what you mean?",
    "assumptions": "What are you taking for granted here?",
    "evidence": "What in your idea makes you think that?",
    "viewpoints": "How would someone else in your story see this?",
    "implications": "And if it goes that way, what happens to your character next?",
    "meta": "What part of this idea are you least sure about?",
}

FALLBACK_BY_MODE = {
    "elicit": "In a sentence or two, what's your idea?",
    "redirect": "That part is yours to write, not mine. What do you picture happening next?",
    "park": "Want to get back to your story idea where we left off?",
}
