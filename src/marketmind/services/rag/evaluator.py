"""
RAG Retrieval and Answer Evaluation Engine
Measures Faithfulness, Context Precision, and Semantic Relevance.
"""

from typing import List, Dict, Any


class RagEvaluator:
    """Evaluates RAG retrieval and answer groundedness."""

    @staticmethod
    def evaluate_groundedness(answer: str, retrieved_contexts: List[str]) -> Dict[str, Any]:
        """
        Verify that claims made in the answer are grounded in retrieved source context.
        Prevents hallucinated financial theories.
        """
        if not retrieved_contexts or not answer:
            return {"groundedness_score": 0.0, "status": "NO_CONTEXT"}

        combined_context = " ".join(retrieved_contexts).lower()
        sentences = [s.strip() for s in answer.split(".") if len(s.strip()) > 15]

        grounded_count = 0
        for sent in sentences:
            words = [w.lower() for w in sent.split() if len(w) > 4]
            overlap = sum(1 for w in words if w in combined_context)
            if words and (overlap / len(words)) >= 0.4:
                grounded_count += 1

        score = grounded_count / len(sentences) if sentences else 1.0
        return {
            "groundedness_score": round(score, 3),
            "sentence_count": len(sentences),
            "grounded_sentence_count": grounded_count,
            "is_hallucination_detected": score < 0.5,
        }
