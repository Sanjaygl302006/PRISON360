"""Feature 1: Explainable Conversation Knowledge Graph."""

from __future__ import annotations

from typing import Dict, List

from sqlalchemy.orm import Session

from app.models.entities import (
    ConversationGraphEdge,
    ConversationGraphNode,
    Recording,
    TranscriptSegment,
)
from app.services.nlp import analyze_text

TOPIC_KEYWORDS = {
    "FAMILY_VISIT": ("family", "mother", "father", "brother", "sister", "visit", "ಕುಟುಂಬ", "परिवार"),
    "LEGAL_COURT": ("court", "lawyer", "bail", "hearing", "judge", "ನ್ಯಾಯಾಲಯ", "अदालत"),
    "HEALTH_WELLBEING": ("doctor", "hospital", "medicine", "health", "sick", "ಆರೋಗ್ಯ", "अस्पताल"),
    "FACILITY_ROUTINE": ("schedule", "shift", "tomorrow", "morning", "food", "waiting"),
}


def build_recording_knowledge_graph(db: Session, rec: Recording) -> Dict[str, List]:
    # Clear previous graph for this recording while preserving original transcript segments
    db.query(ConversationGraphEdge).filter(ConversationGraphEdge.recording_id == rec.id).delete()
    db.query(ConversationGraphNode).filter(ConversationGraphNode.recording_id == rec.id).delete()
    db.flush()

    segments = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.recording_id == rec.id)
        .order_by(TranscriptSegment.start_time_sec.asc())
        .all()
    )

    topic_nodes: Dict[str, ConversationGraphNode] = {}
    nodes: List[ConversationGraphNode] = []
    edges: List[ConversationGraphEdge] = []

    for seg in segments:
        nlp = analyze_text(seg.text, segment_id=seg.id)
        seg_node = ConversationGraphNode(
            recording_id=rec.id,
            prison_id=rec.prison_id,
            node_type="SEGMENT",
            label=f"{seg.speaker_label}: {seg.text[:70]}",
            language=nlp.language,
            source_segment_id=seg.id,
            timestamp_sec=seg.start_time_sec,
            confidence=nlp.sentiment_confidence,
            uncertainty_note=nlp.uncertainty_reason or "Preliminary NLP link; not proof of real-world association.",
            metadata_json={"intent": nlp.intent, "sentiment": nlp.sentiment},
        )
        db.add(seg_node)
        db.flush()
        nodes.append(seg_node)

        lowered = seg.text.lower()
        for topic_code, kws in TOPIC_KEYWORDS.items():
            if any(kw in lowered for kw in kws):
                t_node = topic_nodes.get(topic_code)
                if not t_node:
                    t_node = ConversationGraphNode(
                        recording_id=rec.id,
                        prison_id=rec.prison_id,
                        node_type="TOPIC",
                        label=topic_code.replace("_", " ").title(),
                        language=nlp.language,
                        source_segment_id=seg.id,
                        timestamp_sec=seg.start_time_sec,
                        confidence=0.78,
                        uncertainty_note="Topic inferred from transcript excerpt.",
                    )
                    db.add(t_node)
                    db.flush()
                    topic_nodes[topic_code] = t_node
                    nodes.append(t_node)

                edge = ConversationGraphEdge(
                    recording_id=rec.id,
                    prison_id=rec.prison_id,
                    source_node_id=seg_node.id,
                    target_node_id=t_node.id,
                    relation_type="DISCUSSES_TOPIC",
                    source_segment_id=seg.id,
                    timestamp_sec=seg.start_time_sec,
                    confidence=0.78,
                    provenance=f"Segment @{seg.start_time_sec:.1f}s ({seg.speaker_label})",
                )
                db.add(edge)
                edges.append(edge)

    db.commit()
    return {"nodes": nodes, "edges": edges}
