# Tutor IA Socratic — backend (Persoana 1)

Două sisteme cu aceeași interfață `respond(mesaj, premisă) -> TurnResult`:

| | Sistem propus (`SocraticTutor`) | Baseline (`BaselineTutor`) |
|---|---|---|
| Apeluri LLM / tură | 4 (max. 5) | 1 |
| Reguli | impuse în cod (controller + checker) | doar în prompt |
| Log | JSONL complet (candidați, verdicte checker) | JSONL + audit pasiv al regulilor |

## Rulare
```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...            # modelul: TUTOR_MODEL (implicit claude-sonnet-5-5)

python -m socratic_tutor.cli --system socratic       # chat în terminal (/premisa, /stare, /iesire)
python -m socratic_tutor.cli --system baseline
python -m socratic_tutor.scenarios                   # cele 5 cazuri de test, baseline vs. sistem
python -m socratic_tutor.scenarios --mock            # offline, doar verifică mecanica (NU e evaluare)
python -m pytest -q                                  # 23 teste, fără API
```

## Structura
| Fișier | Rol |
|---|---|
| `tutor.py` | pipeline-ul pe tură: analiză → controller → generare → selecție → checker → fallback |
| `controller.py` | mașina de stări (ELICIT/PROBE/DEEPEN/PARKED), slăbiciune-țintă, clasă de întrebare |
| `checker.py`, `rules.py` | reguli deterministe + verificare LLM, fail-closed |
| `weaknesses.py` | banca de 8 slăbiciuni, 6 clase Paul & Elder, întrebările fallback |
| `prompts.py` | toate prompturile (analyze, generate, select, check, baseline) |
| `llm.py` | client Anthropic + `TurnLLM` (buget de apeluri impus) |
| `logger.py` | JSONL per sesiune + `export_annotation_csv` pentru adnotare manuală |
| `mock_llm.py` | LLM simulat pentru teste |

## Ce trebuie aliniat cu echipa
1. **Cele 8 tipuri de slăbiciuni** (`weaknesses.py`) sunt propunerea mea; înlocuiți-le cu lista din documentul de date.
2. **Stările „SMILE”**: am implementat o mașină de stări simplă în spiritul modelului; ajustați-o dacă lucrarea sursă definește altfel stările.
3. **Integrare cu UI**: `tutor.respond(text, premise=Premise(...))` este tot ce are nevoie frontend-ul; `result.reply` e textul de afișat.
4. Nimic nu a fost rulat cu un LLM real (nu am avut cheie API): prompturile trebuie încercate și ajustate.
