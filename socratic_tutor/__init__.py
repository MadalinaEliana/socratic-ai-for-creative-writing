"""Socratic AI tutor for creative writing — backend (AI architecture, baseline, logging)."""
from .config import Config
from .models import Premise, SessionState, TurnResult
from .tutor import SocraticTutor
from .baseline import BaselineTutor

__all__ = ["Config", "Premise", "SessionState", "TurnResult", "SocraticTutor", "BaselineTutor"]
