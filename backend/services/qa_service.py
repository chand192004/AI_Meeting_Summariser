import asyncio
from typing import List, Dict, Any
import numpy as np
import json
from pathlib import Path
import sys
import os
import re

# Add the parent directory to the path to import existing scripts
sys.path.append(str(Path(__file__).parent.parent.parent))

# Import the local langchain module as a module to avoid conflicts
import importlib.util
spec = importlib.util.spec_from_file_location("langchain", Path(__file__).parent.parent.parent / "langchain.py")
langchain_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(langchain_module)

from db_models import Database, Embedding

class QAService:
    def __init__(self):
        self.db = Database()
        self.embedding_model = None
        self.chat_model = None
        self.chunk_size = 1000  # Characters per chunk
        self.chunk_overlap = 200  # Characters overlap between chunks

    def _get_embedding_model(self):
        if self.embedding_model is None:
            from sentence_transformers import SentenceTransformer
            self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
        return self.embedding_model

    def _get_chat_model(self):
        if self.chat_model is None:
            self.chat_model = langchain_module.HuggingFaceChatModel()
        return self.chat_model
    
    async def create_embeddings(self, video_id: str, diarization_result: Dict[str, Any]):
        """Create embeddings for RAG-based Q&A"""
        return await asyncio.to_thread(self._create_embeddings_sync, video_id, diarization_result)

    def _create_embeddings_sync(self, video_id: str, diarization_result: Dict[str, Any]):
        try:
            # Create text chunks from diarization result
            chunks = self._create_chunks(diarization_result)
            
            # Create embeddings for each chunk
            for i, chunk in enumerate(chunks):
                text = chunk['text']
                metadata = chunk['metadata']
                
                # Generate embedding
                embedding_vector = self._get_embedding_model().encode(text).tolist()
                
                # Store in database
                embedding_record = Embedding(
                    video_id=video_id,
                    chunk_text=text,
                    embedding=embedding_vector,
                    chunk_metadata=metadata
                )
                self.db.create_embedding(embedding_record)
                
        except Exception as e:
            raise Exception(f"Embedding creation failed: {str(e)}")
    
    async def answer_question(self, video_id: str, question: str) -> Dict[str, Any]:
        """Answer a question from the uploaded video's transcript and summary."""
        chunks = []
        summary_record = self.db.get_summary(video_id)
        summary_sections = self._parse_summary_sections(summary_record.content if summary_record else "")

        try:
            embeddings = self.db.get_embeddings(video_id)
            if embeddings:
                question_embedding = self._get_embedding_model().encode(question).tolist()
                relevant_embeddings = self._find_relevant_chunks(question_embedding, embeddings)
                chunks = [chunk.chunk_text for chunk in relevant_embeddings]
        except Exception as embedding_error:
            print(f"Embedding search skipped for {video_id}: {embedding_error}")

        if not chunks:
            chunks = self._find_relevant_transcript_chunks(video_id, question)

        if not chunks:
            return {
                "answer": (
                    "I do not have enough meeting content to answer that yet. "
                    "Once the recording finishes processing, I should be able to answer from the transcript."
                ),
                "relevant_chunks": [],
                "answer_sections": [
                    {
                        "title": "What is missing",
                        "content": "The transcript or summary is not ready yet, so I do not have enough evidence to answer responsibly."
                    }
                ],
                "follow_up_questions": [
                    "Has the meeting finished processing yet?",
                    "Can you try this again once the transcript file is ready?"
                ],
                "grounded": False,
            }

        context = "\n\n".join(chunks[:5])
        summary_snapshot = "\n".join(
            f"{title}: {content}"
            for title, content in summary_sections.items()
            if content
        )

        try:
            answer = await self._generate_answer(question, context, summary_snapshot)
        except Exception as llm_error:
            print(f"LLM Q&A skipped for {video_id}: {llm_error}")
            answer = self._generate_extractive_answer(question, chunks, summary_sections)

        return {
            "answer": answer.strip(),
            "relevant_chunks": chunks[:3],
            "answer_sections": self._build_answer_sections(question, chunks[:3], summary_sections),
            "follow_up_questions": self._suggest_follow_ups(question),
            "grounded": True,
        }
    
    def _create_chunks(self, diarization_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Create text chunks from diarization result"""
        chunks = []
        
        if 'segments' in diarization_result:
            current_chunk = ""
            current_metadata = {
                "speakers": set(),
                "start_time": None,
                "end_time": None
            }
            
            for segment in diarization_result['segments']:
                text = segment.get('text', '')
                speaker = segment.get('speaker', 'UNKNOWN')
                start_time = segment.get('start', 0)
                end_time = segment.get('end', 0)
                
                # Initialize start time for first segment
                if current_metadata["start_time"] is None:
                    current_metadata["start_time"] = start_time
                
                # Check if adding this segment would exceed chunk size
                if len(current_chunk) + len(text) > self.chunk_size and current_chunk:
                    # Save current chunk
                    chunks.append({
                        "text": current_chunk.strip(),
                        "metadata": {
                            "speakers": list(current_metadata["speakers"]),
                            "start_time": current_metadata["start_time"],
                            "end_time": current_metadata["end_time"]
                        }
                    })
                    
                    # Start new chunk with overlap
                    overlap_text = current_chunk[-self.chunk_overlap:] if len(current_chunk) > self.chunk_overlap else current_chunk
                    current_chunk = overlap_text + " " + text
                    current_metadata = {
                        "speakers": {speaker},
                        "start_time": start_time,
                        "end_time": end_time
                    }
                else:
                    # Add to current chunk
                    current_chunk += " " + text
                    current_metadata["speakers"].add(speaker)
                    current_metadata["end_time"] = end_time
            
            # Save final chunk if it exists
            if current_chunk.strip():
                chunks.append({
                    "text": current_chunk.strip(),
                    "metadata": {
                        "speakers": list(current_metadata["speakers"]),
                        "start_time": current_metadata["start_time"],
                        "end_time": current_metadata["end_time"]
                    }
                })
        
        return chunks

    def _find_relevant_transcript_chunks(self, video_id: str, question: str, top_k: int = 5) -> List[str]:
        transcript = self.db.get_transcript(video_id)
        summary = self.db.get_summary(video_id)
        intent = self._classify_question(question)

        candidate_chunks = []
        if summary and summary.content:
            summary_sections = self._parse_summary_sections(summary.content)
            if summary_sections:
                if intent == "decisions" and summary_sections.get("Decisions"):
                    candidate_chunks.append(f"Decisions: {summary_sections['Decisions']}")
                elif intent == "actions" and summary_sections.get("Action Items"):
                    candidate_chunks.append(f"Action Items: {summary_sections['Action Items']}")
                else:
                    for title, content in summary_sections.items():
                        if content:
                            candidate_chunks.append(f"{title}: {content}")
            else:
                candidate_chunks.extend(self._split_text(summary.content, max_chars=900))

        if transcript:
            serialized = self.db.serialize_transcript(transcript)
            segments = serialized.get("segments", []) if serialized else []
            if segments:
                for segment in segments:
                    speaker = segment.get("speaker") or "SPEAKER_00"
                    start = segment.get("start", 0)
                    end = segment.get("end", 0)
                    text = segment.get("text", "").strip()
                    if text:
                        candidate_chunks.append(f"[{start:.2f} - {end:.2f}] {speaker}: {text}")
            elif serialized and serialized.get("text"):
                candidate_chunks.extend(self._split_text(serialized["text"], max_chars=900))

        if not candidate_chunks:
            return []

        question_terms = self._keywords(question)
        if not question_terms:
            return candidate_chunks[:top_k]

        scored_chunks = []
        for chunk in candidate_chunks:
            chunk_terms = self._keywords(chunk)
            overlap = len(question_terms.intersection(chunk_terms))
            speaker_bonus = 1 if "speaker" in question_terms and "SPEAKER_" in chunk else 0
            scored_chunks.append((overlap + speaker_bonus, chunk))

        scored_chunks.sort(key=lambda item: item[0], reverse=True)
        best = [chunk for score, chunk in scored_chunks[:top_k] if score > 0]
        return best or candidate_chunks[:top_k]

    def _generate_extractive_answer(
        self,
        question: str,
        chunks: List[str],
        summary_sections: Dict[str, str],
    ) -> str:
        intent = self._classify_question(question)
        summary_focus = self._best_summary_section(intent, summary_sections)

        if summary_focus and not self._looks_uncertain(summary_focus):
            return f"From the meeting, the clearest answer is: {self._condense_section_text(summary_focus)}"

        if intent in {"decisions", "actions"} and not self._has_intent_signals(intent, chunks):
            if intent == "decisions":
                return (
                    "I did not find a clearly stated decision in the meeting material I have. "
                    "This conversation reads more like an interview and evaluation than a decision-making discussion."
                )
            return (
                "I did not find a clearly stated action item or owner in the meeting material I have. "
                "The conversation looks more reflective than task-oriented."
            )

        lower_question = question.lower()
        context = "\n".join(chunks[:5])

        if "speaker" in lower_question or "who" in lower_question:
            speakers = sorted(set(re.findall(r"SPEAKER_\d+", context)))
            if speakers:
                return (
                    "I cannot safely turn the speaker labels into real names, but the meeting sections closest to your question involve "
                    + self._join_human_list(speakers[:4])
                    + "."
                )

        if intent == "support":
            return "The best support for that answer is in the transcript moments I pulled below. I chose the sections with the strongest overlap with your question."

        first_chunk = self._truncate(chunks[0], 240) if chunks else ""
        second_chunk = self._truncate(chunks[1], 200) if len(chunks) > 1 else ""

        if second_chunk:
            return (
                f"The most relevant parts of the meeting point in this direction: {first_chunk} "
                f"I also found another nearby moment that helps confirm it: {second_chunk}"
            )

        if first_chunk:
            return f"The closest match I found in the meeting is this: {first_chunk}"

        return "I found a few relevant meeting moments, but not enough to give a confident answer yet."

    def _split_text(self, text: str, max_chars: int = 900) -> List[str]:
        words = text.split()
        chunks = []
        current = []
        current_len = 0

        for word in words:
            if current and current_len + len(word) + 1 > max_chars:
                chunks.append(" ".join(current))
                current = [word]
                current_len = len(word)
            else:
                current.append(word)
                current_len += len(word) + 1

        if current:
            chunks.append(" ".join(current))
        return chunks

    def _keywords(self, text: str) -> set[str]:
        stop_words = {
            "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
            "i", "in", "is", "it", "of", "on", "or", "that", "the", "this", "to",
            "was", "were", "what", "when", "where", "which", "who", "why", "with",
        }
        return {
            word for word in re.findall(r"[a-zA-Z0-9_]+", text.lower())
            if len(word) > 2 and word not in stop_words
        }
    
    def _find_relevant_chunks(self, question_embedding: List[float], embeddings: List[Embedding], top_k: int = 3) -> List[Embedding]:
        """Find most relevant chunks using cosine similarity"""
        similarities = []
        
        for embedding in embeddings:
            # Calculate cosine similarity
            stored_embedding = np.array(embedding.embedding)
            question_emb = np.array(question_embedding)
            
            similarity = np.dot(stored_embedding, question_emb) / (
                np.linalg.norm(stored_embedding) * np.linalg.norm(question_emb)
            )
            similarities.append((similarity, embedding))
        
        # Sort by similarity and return top_k
        similarities.sort(key=lambda x: x[0], reverse=True)
        return [embedding for _, embedding in similarities[:top_k]]
    
    async def _generate_answer(self, question: str, context: str, summary_snapshot: str) -> str:
        """Generate answer using LLM with context"""
        qa_template = """
        You are a warm, careful meeting assistant.
        Answer like a helpful teammate who actually listened to the meeting.
        Use only the supplied summary snapshot and transcript context.
        If the context is incomplete, say that plainly instead of guessing.
        Keep the main answer to 2-4 sentences.
        Sound natural, grounded, and specific.
        
        Summary snapshot:
        {summary_snapshot}

        Transcript context:
        {context}
        
        Question: {question}
        
        Answer:
        """
        
        result = self._get_chat_model().run(
            qa_template,
            context=context,
            question=question,
            summary_snapshot=summary_snapshot or "No summary snapshot available.",
        )
        return result

    def _build_answer_sections(
        self,
        question: str,
        chunks: List[str],
        summary_sections: Dict[str, str],
    ) -> List[Dict[str, str]]:
        sections = []
        summary_focus = self._best_summary_section(self._classify_question(question), summary_sections)
        if summary_focus and not self._looks_uncertain(summary_focus):
            sections.append({
                "title": "Meeting thread",
                "content": summary_focus,
            })

        if chunks:
            evidence = "\n".join(f"- {self._truncate(chunk, 220)}" for chunk in chunks[:3])
            sections.append({
                "title": "What in the meeting supports that",
                "content": evidence,
            })

        sections.append({
            "title": "A careful note",
            "content": self._guidance_for_question(question),
        })
        return sections

    def _suggest_follow_ups(self, question: str) -> List[str]:
        lower_question = question.lower()
        if "decision" in lower_question or "action" in lower_question or "task" in lower_question:
            return [
                "Who seems to own each follow-up?",
                "Which decisions still sounded tentative?",
                "Were any deadlines or next checkpoints mentioned?"
            ]
        if "speaker" in lower_question or "who" in lower_question:
            return [
                "What did each speaker contribute to this topic?",
                "Which speaker returned to this issue most often?",
                "Can you walk me through that speaker's timeline?"
            ]
        return [
            "What were the biggest decisions from this meeting?",
            "What follow-up tasks came out of it?",
            "Which transcript moments best support that answer?"
        ]

    def _guidance_for_question(self, question: str) -> str:
        lower_question = question.lower()
        if "summary" in lower_question or "topic" in lower_question:
            return "This is a good quick read, but I would still skim the downloaded transcript if you need nuance or exact wording."
        if "decision" in lower_question or "action" in lower_question or "task" in lower_question:
            return "Before you share this as a final action list, confirm owners, dates, and wording against the downloaded transcript file."
        return "This answer is grounded in the closest transcript matches. If you need exact wording, double-check the downloaded transcript file."

    def _truncate(self, text: str, max_chars: int) -> str:
        if len(text) <= max_chars:
            return text
        return text[: max_chars - 3].rstrip() + "..."

    def _parse_summary_sections(self, summary_content: str) -> Dict[str, str]:
        headings = {
            "overview": "Overview",
            "key topics": "Key Topics",
            "decisions": "Decisions",
            "action items": "Action Items",
            "speaker notes": "Speaker Notes",
            "transcript overview": "Overview",
            "speakers detected": "Speaker Notes",
        }
        sections: Dict[str, List[str]] = {}
        current_heading = None

        for raw_line in summary_content.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            if line.lower() == "meeting summary":
                continue
            if line.startswith("AI summary generation was skipped:") or line.startswith("Bad request:") or line.startswith("{'message':"):
                continue

            normalized = line.rstrip(":").strip().lower()
            if normalized in headings:
                current_heading = headings[normalized]
                sections.setdefault(current_heading, [])
                continue

            if current_heading:
                sections[current_heading].append(line.lstrip("- ").strip())

        return {
            heading: "\n".join(lines).strip()
            for heading, lines in sections.items()
            if any(line.strip() for line in lines)
        }

    def _classify_question(self, question: str) -> str:
        lower_question = question.lower()
        if any(term in lower_question for term in ["decision", "decide", "agreed"]):
            return "decisions"
        if any(term in lower_question for term in ["action", "task", "follow-up", "follow up", "next step", "owner", "deadline"]):
            return "actions"
        if any(term in lower_question for term in ["speaker", "who said", "who mentioned", "who talked", "who contributed", "who"]):
            return "speaker"
        if any(term in lower_question for term in ["support", "evidence", "where", "which section", "which part"]):
            return "support"
        if any(term in lower_question for term in ["summary", "main topic", "main topics", "big picture", "overview", "key point"]):
            return "summary"
        return "general"

    def _best_summary_section(self, intent: str, summary_sections: Dict[str, str]) -> str:
        if intent == "decisions":
            return summary_sections.get("Decisions", "")
        if intent == "actions":
            return summary_sections.get("Action Items", "")
        if intent == "speaker":
            return summary_sections.get("Speaker Notes", "")
        if intent == "summary":
            return summary_sections.get("Key Topics") or summary_sections.get("Overview", "")
        return summary_sections.get("Overview") or summary_sections.get("Key Topics", "")

    def _looks_uncertain(self, text: str) -> bool:
        normalized = text.lower()
        return (
            not normalized
            or "not clearly stated in the transcript" in normalized
            or "not available" in normalized
        )

    def _condense_section_text(self, text: str, max_items: int = 3) -> str:
        lines = [line.strip(" -\t") for line in text.splitlines() if line.strip()]
        if not lines:
            return text.strip()
        return "; ".join(lines[:max_items])

    def _join_human_list(self, items: List[str]) -> str:
        if not items:
            return ""
        if len(items) == 1:
            return items[0]
        if len(items) == 2:
            return f"{items[0]} and {items[1]}"
        return f"{', '.join(items[:-1])}, and {items[-1]}"

    def _has_intent_signals(self, intent: str, chunks: List[str]) -> bool:
        signal_map = {
            "decisions": ["decide", "decision", "agreed", "approved", "selected", "chose", "final"],
            "actions": ["action", "follow-up", "follow up", "next step", "owner", "deadline", "task", "responsible"],
        }
        signals = signal_map.get(intent, [])
        if not signals:
            return False

        lowered_chunks = [chunk.lower() for chunk in chunks[:5]]
        return any(signal in chunk for signal in signals for chunk in lowered_chunks)
