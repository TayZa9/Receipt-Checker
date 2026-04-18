from .cli import main
from .models import MatchResult, MatchRunSummary, OrderRecord, ReceiptRecord
from .ocr import ensure_tesseract_available, extract_text
from .parser import extract_amount, extract_date
from .service import build_receipts_dataframe, build_results_dataframe, group_receipts_by_date, run_matching

__all__ = [
    "MatchResult",
    "MatchRunSummary",
    "OrderRecord",
    "ReceiptRecord",
    "build_receipts_dataframe",
    "build_results_dataframe",
    "ensure_tesseract_available",
    "extract_amount",
    "extract_date",
    "extract_text",
    "group_receipts_by_date",
    "main",
    "run_matching",
]
