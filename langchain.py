from langchain_huggingface import HuggingFaceEndpoint, ChatHuggingFace
from langchain_core.prompts import ChatPromptTemplate
import os
from dotenv import load_dotenv
import pandas as pd

class HuggingFaceChatModel:

    def __init__(self, model_name="mistralai/Mistral-7B-Instruct-v0.2", temperature=0.3, max_new_tokens=1500):
        load_dotenv()
        self.token = os.getenv("HF_TOKEN")

        if not self.token:
            raise ValueError("HF_TOKEN not found in environment variables.")  

        # Step 1: Define the llm
        self.llm = HuggingFaceEndpoint(
            repo_id=model_name,
            temperature=temperature,
            max_new_tokens=max_new_tokens,
            huggingfacehub_api_token=self.token
        )

        self.model = ChatHuggingFace(llm=self.llm)

    def run(self, prompt_template: str, **kwargs):
        prompt = ChatPromptTemplate.from_template(prompt_template)

        chain = prompt | self.model

        result = chain.invoke(kwargs)  


        if hasattr(result, "content"):
            return result.content
        if isinstance(result, dict) and "content" in result:
            return result["content"]
        return str(result)
    
    def answer_question(self, question: str, context: str, concise: bool = False) -> str:
        """
        Answer a user question grounded in the provided context (summary/transcript).

        Args:
            question (str): The user's question.
            context (str): The meeting summary or transcript text to use as context.
            concise (bool): If True, ask the model to keep answers short.

        Returns:
            str: The model's answer.
        """
        # Instruction: must use only the provided context and avoid hallucination
        brevity = "Please answer briefly." if concise else "Please answer in a clear, complete, and factual manner."
        prompt_template = (
            "You are an expert meeting QA assistant. Use ONLY the information in the provided CONTEXT to answer the question. "
            "If the answer is not present in the CONTEXT, say 'Not enough information in the provided context.' Do NOT hallucinate.\n\n"
            "CONTEXT:\n{context}\n\n"
            "QUESTION:\n{question}\n\n"
            f"{brevity}\n\n"
            "Answer:"
        )

        return self.run(prompt_template, context=context, question=question)

    def chat_with_summary(self, summary_text: str):
        """
        Interactive Q&A session about the meeting summary.
        Allows the user to ask multiple questions.
        """

        print("\n✅ Meeting summary ready. You can now ask questions.")
        print("Type 'exit' to stop.\n")

        while True:
            question = input("💬 Ask a question about the meeting: ").strip()

            if question.lower() in ["exit", "quit"]:
                print("👋 Ending meeting QA session.")
                break

            answer = self.answer_question(
                question=question,
                context=summary_text,
                concise=False
            )

            print("\n🧠 Answer:", answer, "\n")


# ---------------- Example Usage ----------------
if __name__ == "__main__":
    model = HuggingFaceChatModel()

    df = pd.read_csv("diarized_result.csv")

    lines = []
    for _, row in df.iterrows():
        start = getattr(row, "start", None)  
        end = getattr(row, "end", None)
        speaker = getattr(row, "speaker", "Unknown")
        text = getattr(row, "text", "")
        try:
            line = f"[{float(start):.2f} - {float(end):.2f}] {speaker}: {str(text).strip()}"
        except Exception:
            line = f"[{start} - {end}] {speaker}: {str(text).strip()}"
        lines.append(line)

    transcript_text = "\n".join(lines)  

    prompt_text = '''You are a highly skilled meeting summarization and dialogue analysis expert.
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

    combined_template = prompt_text + "\n\nHuman: Please generate the meeting summary for the following transcript:\n{transcript}"  

    result = model.run(combined_template, transcript=transcript_text)  

    # save the result to a .md file
    with open("meeting_summary_langchain.md", "w", encoding="utf-8") as f:
        f.write(result)

    # print(result)

    summary_text = result.strip()

    # start interactive Q&A session
    model.chat_with_summary(summary_text)