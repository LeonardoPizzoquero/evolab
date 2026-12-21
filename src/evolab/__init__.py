"""evolab: an algorithm-evolution arena where any AI agent is the mutator."""

from evolab.archive import Archive, Candidate
from evolab.problem import Problem, find_problem, list_problems
from evolab.runner import EvalResult, evaluate

__all__ = [
    "Archive",
    "Candidate",
    "EvalResult",
    "Problem",
    "evaluate",
    "find_problem",
    "list_problems",
]
__version__ = "0.3.1"
