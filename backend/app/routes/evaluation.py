from typing import Optional
from fastapi import APIRouter, HTTPException

from app.database import db
from app.evaluation.evaluate import (
    evaluate_end_to_end_llm,
    evaluate_retrieval_suite,
    load_eval_dataset,
    run_ablation_comparison,
)

router = APIRouter(prefix="/api/evaluation", tags=["Evaluation & Metrics"])


@router.get("/dataset")
def get_eval_dataset():
    return {"questions": load_eval_dataset()}


@router.post("/run-retrieval")
def run_retrieval_eval(
    top_k: int = 5,
    use_hybrid: bool = True,
    deduplicate: bool = True,
    include_ablation: bool = True,
):
    main_res = evaluate_retrieval_suite(top_k=top_k, use_hybrid=use_hybrid, deduplicate=deduplicate)
    ablation = run_ablation_comparison() if include_ablation else []
    return {"evaluation": main_res, "ablation": ablation}


@router.post("/run-e2e")
async def run_e2e_eval(provider: Optional[str] = None, model: Optional[str] = None):
    try:
        return await evaluate_end_to_end_llm(provider=provider, model=model)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"End-to-end evaluation failed: {exc}")


@router.get("/observability")
def get_observability():
    return db.get_observability_stats()
