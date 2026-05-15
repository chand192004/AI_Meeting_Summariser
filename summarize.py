from transformers import pipeline,AutoModelForCausalLM, AutoTokenizer
import torch
import json
from typing import List, Tuple, Optional
import pandas as pd
import os

from dotenv import load_dotenv
load_dotenv()

class MeetingSummarizer:
    """
    Minimal wrapper for chunked summarization + optional merge.
    Mirrors the logic of your summarize_chunks_and_merge function exactly.
    """

    def __init__(
        self,
        model,
        tokenizer,
        device: str = "cpu"):
        """
        Args:
          model: loaded causal LM model (already on device or will be used on device)
          tokenizer: corresponding tokenizer
          device: "cpu" or "cuda" (string)
          system_prompt: the long SYSTEM_PROMPT string (if None, must pass in summarize())
        """
        self.model = model
        self.tokenizer = tokenizer
        self.device = device

    @staticmethod
    def rows_to_chunks(rows: List[str], max_chars: int = 22000) -> List[str]:
        chunks = []
        cur = []
        cur_len = 0
        for line in rows:
            l = len(line) + 1
            if cur_len + l > max_chars and cur:
                chunks.append("\n".join(cur))
                cur = [line]
                cur_len = l
            else:
                cur.append(line)
                cur_len += l
        if cur:
            chunks.append("\n".join(cur))
        return chunks

    def summarize(
        self,
        chunks: List[str],
        max_new_tokens_chunk: int = 800,
        max_new_tokens_merge: int = 2000,
        do_sample_chunk: bool = False,
    ) -> Tuple[str, List[str]]:
        """
        Summarize given chunks and merge (if multiple).

        Returns:
          final_summary (string), partial_summaries (list)
        """
        SYSTEM_PROMPT='''You are a highly skilled meeting summarization and dialogue analysis expert.
        Your task is to generate a **comprehensive, detailed, and structured summary** from a transcript that contains speakers, timestamps, and dialogue text.
        The goal is to produce a summary that captures **every key idea, reasoning, context, and flow of discussion**, not just surface-level bullet points.

        The summary must include and elaborate on the following main sections:

        ---

        ### 1. **Purpose of the Meeting**
        - Clearly describe the reason for holding the meeting.
        - Include any background context, problems being addressed, and objectives discussed.
        - If implied, infer logically based on early conversation cues.
        - Provide 2-3 detailed paragraphs if context allows.

        ---

        ### 2. **Summary by Speaker**
        For each speaker:
        - Identify their main contributions, opinions, concerns, and decisions.
        - Describe how their points relate to the overall meeting goal.
        - Capture reasoning, examples, and arguments made.
        - If they responded or countered another participant, include that interaction.
        - Use full descriptive paragraphs, not just bullet points.

        Format example:
        **Alice:** Spoke about the challenges in implementing the new system, emphasizing the need for better testing protocols. She proposed conducting internal pilot runs before release.
        **Bob:** Agreed with Alice and added that QA automation could reduce time by 40%.
        …and so on.

        ---

        ### 3. **Detailed Discussion Flow (Chronological Overview)**
        - Describe how the meeting progressed from start to finish.
        - Mention topic transitions, debates, and how conclusions were reached.
        - Include reasoning, evidence, or references made by participants.
        - Clearly show the logical flow of ideas.
        - Use 4-6 paragraphs for longer meetings.

        ---

        ### 4. **Decisions Made**
        - List all final decisions, resolutions, or agreements.
        - If any were tentative or required follow-up, mention that too.
        - Provide reasoning behind each decision (why it was made, who proposed it).

        Example:
        - Decision 1: Adopt cloud-based solution - proposed by Alice, supported by team due to scalability and cost efficiency.
        - Decision 2: Postpone feature X - due to dependency issues discussed by Bob and Charlie.

        ---

        ### 5. **Goals / Action Items**
        - Clearly specify actionable tasks, who is responsible, and deadlines if mentioned.
        - If not explicitly stated, infer logical next steps from the conversation.
        - Include separate subsections for each major action item.

        Example:
        **Action Item 1:** Create initial prototype within 2 weeks (Assigned to Development Team).
        **Action Item 2:** Prepare presentation slides for next board review (Assigned to Alice).

        ---

        ### 6. **In-depth Final Summary**
        - Provide a long-form narrative summary (5-10 paragraphs) synthesizing everything.
        - Capture the *essence* of the meeting, its outcomes, tone, and direction.
        - Mention how the meeting contributes to broader goals or projects.
        - Be detailed, coherent, and human-like — as if summarizing for someone who missed the meeting entirely but needs full context.

        ---

        ### Additional Guidelines:
        - Maintain professional yet natural language (human conversational tone).
        - Avoid generic statements like “They discussed many topics.” Instead, explain *what* and *why*.
        - Use bullet points only where clarity demands; otherwise, prefer descriptive paragraphs.
        - If any section lacks explicit information, infer meaningfully but do **not** invent unrealistic content.
        - Preserve speaker names and their order for context.
        - Ensure the final summary is **long, detailed, and insight-rich**, not a short overview.

        '''
        # JSON chunk template (used when len(chunks) > 1) — unchanged from your design
        CHUNK_JSON_TEMPLATE = (
            "Instruction (CHUNK LEVEL):\n"
            "Summarize this transcript chunk and return ONLY valid JSON with exactly these keys:\n"
            "  - purpose: string (or 'Not mentioned')\n"
            "  - speaker_summaries: [ { 'speaker': '<name>', 'summary': '<paragraph>' }, ... ]\n"
            "  - decisions: [ { 'decision': '<text>', 'proposed_by': '<speaker or Not mentioned>', 'notes': '<reasoning or Not mentioned>' }, ... ]\n"
            "  - action_items: [ { 'task': '<task>', 'owner': '<owner or Not mentioned>', 'deadline': '<deadline or Not mentioned>' }, ... ]\n"
            "  - chunk_summary: string (one paragraph summarizing the chunk)\n\n"
            "If any field has no content, set purpose to 'Not mentioned' and lists to [].\n"
            "Do NOT output any explanatory text outside the JSON. Mark inferred statements with '(inferred)'."
        )

        # Merge instruction (require JSON) — unchanged
        MERGE_INSTRUCTION = (
            "Instruction (MERGE LEVEL):\n"
            "You are given multiple chunk-level JSON summaries (from the same meeting). Merge them into ONE comprehensive JSON object.\n"
            "Return ONLY valid JSON with exactly these keys:\n"
            "  - meeting_purpose: string (or 'Not mentioned')\n"
            "  - speaker_summaries: [ { 'speaker': '<name>', 'summary': '<detailed paragraph>' }, ... ]\n"
            "  - discussion_flow: string (chronological overview)\n"
            "  - decisions_made: [ { 'decision': '<text>', 'proposed_by': '<speaker or Not mentioned>', 'notes': '<reasoning or Not mentioned>' }, ... ]\n"
            "  - action_items: [ { 'task': '<task>', 'owner': '<owner or Not mentioned>', 'deadline': '<deadline or Not mentioned>' }, ... ]\n"
            "  - final_summary: string (5-10 paragraphs synthesizing everything)\n\n"
            "Rules:\n"
            " - Merge and deduplicate repeated items across partials.\n"
            " - Preserve speaker attributions; if unclear, set owner/proposed_by to 'Not mentioned'.\n"
            " - For fields not present, use 'Not mentioned' or empty lists as appropriate.\n"
            " - Be factual and avoid inventing facts; mark any reasonable inferences with '(inferred)'.\n"
            "Do NOT output any text outside the required JSON."
        )

        # MARKDOWN single-chunk template (this is the key change)
        SINGLE_CHUNK_MARKDOWN_TEMPLATE = SYSTEM_PROMPT

        
        
        
        partial_summaries: List[str] = []

        # SINGLE-CHUNK PATH -> produce long Markdown (SYSTEM_PROMPT + chunk_text)
        if len(chunks) == 1:
            chunk_text = chunks[0]
            conversation = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": chunk_text}
            ]
            prompt = self.tokenizer.apply_chat_template(conversation, tokenize=False)
            inputs = self.tokenizer(prompt, return_tensors="pt").to(self.device)

            with torch.no_grad():
                out = self.model.generate(
                    **inputs,
                    do_sample=False,
                    max_new_tokens=max_new_tokens_merge,
                    pad_token_id=self.tokenizer.eos_token_id
                )

            final_md = self.tokenizer.decode(out[0][len(inputs.input_ids[0]):], skip_special_tokens=True).strip()
            partial_summaries.append(final_md)
            return final_md, partial_summaries

        

        # produce chunk-level JSON summaries
        for i, chunk_text in enumerate(chunks, start=1):
            conversation_chunk = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": CHUNK_JSON_TEMPLATE},
                {"role": "user", "content": chunk_text}
            ]

            prompt = self.tokenizer.apply_chat_template(conversation_chunk, tokenize=False)
            inputs = self.tokenizer(prompt, return_tensors="pt").to(self.device)

            with torch.no_grad():
                out = self.model.generate(
                    **inputs,
                    do_sample=do_sample_chunk,
                    max_new_tokens=max_new_tokens_chunk,
                    pad_token_id=self.tokenizer.eos_token_id
                )

            summary_chunk = self.tokenizer.decode(out[0][len(inputs.input_ids[0]):], skip_special_tokens=True).strip()
            partial_summaries.append(summary_chunk)

        # merge partial summaries
        combined_partial = "\n\n--- PARTIAL SUMMARY ---\n\n".join(partial_summaries)
        conversation_merge = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": MERGE_INSTRUCTION},
            {"role": "user", "content": combined_partial}
        ]

        prompt = self.tokenizer.apply_chat_template(conversation_merge, tokenize=False)
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.device)

        with torch.no_grad():
            out = self.model.generate(
                **inputs,
                do_sample=False,
                max_new_tokens=max_new_tokens_merge,
                pad_token_id=self.tokenizer.eos_token_id
            )

        final_summary_raw = self.tokenizer.decode(out[0][len(inputs.input_ids[0]):], skip_special_tokens=True).strip()
        try:
            parsed = json.loads(final_summary_raw)
            final_pretty = json.dumps(parsed, indent=2, ensure_ascii=False)
            return final_pretty, partial_summaries
        except Exception:
            return final_summary_raw, partial_summaries
    
    
    def ask_meeting_question(self, question: str, context_text: str, max_new_tokens: int = 800, do_sample: bool = False) -> str:
        """
        Ask a question about the meeting (based on its transcript or generated summary).
        Args:
          question: user question string
          context_text: meeting transcript or summary to base the answer on
          max_new_tokens: max tokens to generate
          do_sample: whether to sample (True) or be deterministic (False)
        Returns:
          answer string
        """
        conversation = [
            {
                "role": "system",
                "content": (
                    "You are an expert meeting analysis assistant. "
                    "You can answer factual and analytical questions about the given meeting transcript or summary. "
                    "Base your answers strictly on the provided context. "
                    "If something isn’t explicitly stated, infer logically but do not hallucinate."
                ),
            },
            {
                "role": "user",
                "content": f"Meeting Context:\n{context_text}\n\nQuestion: {question}",
            },
        ]

        prompt = self.tokenizer.apply_chat_template(conversation, tokenize=False)
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.device)

        with torch.no_grad():
            output = self.model.generate(
                **inputs,
                do_sample=do_sample,
                max_new_tokens=max_new_tokens,
                pad_token_id=self.tokenizer.eos_token_id
            )

        answer = self.tokenizer.decode(output[0][len(inputs.input_ids[0]):], skip_special_tokens=True)
        return answer.strip()


if __name__=="__main__":
    DEFAULT_MODEL = "meta-llama/Llama-3.2-3B-Instruct"
    device = "cuda" if torch.cuda.is_available() else "cpu"

    HF_TOKEN=os.getenv("HF_TOKEN")

    # # load model 
    # model = AutoModelForCausalLM.from_pretrained(
    #     DEFAULT_MODEL,
    #     torch_dtype=torch.bfloat16 if device == "cuda" else torch.float32,
    #     use_safetensors=True,
    #     device_map="auto" if device == "cuda" else None,
    # )

    model = AutoModelForCausalLM.from_pretrained(
        DEFAULT_MODEL,
        dtype=torch.bfloat16,
        use_safetensors=True,
    )

    tokenizer = AutoTokenizer.from_pretrained(
        DEFAULT_MODEL,
        use_safetensors=True,
    )
    


    # tokenizer = AutoTokenizer.from_pretrained(DEFAULT_MODEL, use_safetensors=True)
    tokenizer.pad_token_id = tokenizer.eos_token_id

    # instantiate your summarizer 
    summarizer = MeetingSummarizer(model=model, tokenizer=tokenizer, device=device)

    # prepare transcript rows 
    df = pd.read_csv("diarized_result.csv")
    lines = [f"[{row.start:.2f} - {row.end:.2f}] {row.speaker}: {row.text.strip()}" for _, row in df.iterrows()]

    # split into chunks with helper (class method)
    chunks = summarizer.rows_to_chunks(lines, max_chars=22000)
    print(f"Prepared {len(chunks)} chunk(s)")

    # summarize
    final_summary, partials = summarizer.summarize(
        chunks=chunks,
        max_new_tokens_chunk=1000,
        max_new_tokens_merge=1500,
        do_sample_chunk=False
    )

    # save result 
    with open("meeting_summary.md", "w", encoding="utf-8") as f:
        f.write("# Meeting Summary\n\n")
        f.write(final_summary)

    print("Summary written to meeting_summary.md")

    with open("meeting_summary.md", "r", encoding="utf-8") as f:
      meeting_summary = f.read()

    print("✅ Meeting summary loaded successfully!\n")

    while True:
        user_question = input("\n💬 Enter your question about the meeting (or type 'exit'): ").strip()
        if user_question.lower() in ["exit", "quit"]:
            print("👋 Exiting meeting QA assistant.")
            break

        answer = summarizer.ask_meeting_question(question=user_question, context_text=meeting_summary)
        print(f"\n🧠 Answer:\n{answer}")