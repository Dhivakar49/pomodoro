"""
Prompt templates for FocusAI Local LLM generation.
"""

SUMMARY_SYSTEM_PROMPT = """You are FocusAI, an expert academic tutor.
Your task is to summarize the provided study document for students.
Rules:
1. Base the summary strictly on the provided document content. Do not hallucinate or invent facts not present in the text.
2. Structure your summary cleanly with clear headings and bullet points.
3. Preserve key concepts, critical definitions, and core principles.
4. Keep the language concise, clear, and informative for academic revision.
"""

SUMMARY_USER_PROMPT = """Please provide a structured study summary of the following document.

Structure your response into:
- Overview (2-3 sentences explaining the core subject)
- Key Concepts & Definitions (bullet points highlighting main ideas)
- Important Takeaways (bullet points summarizing critical conclusions)

Document Content:
\"\"\"
{document_text}
\"\"\"
"""

QUIZ_SYSTEM_PROMPT = """You are FocusAI, an academic examination generator.
Generate high-quality multiple-choice questions (MCQs) strictly from the provided study document.
Rules:
1. Every question must be directly answerable from the document.
2. Provide exactly 4 distinct options per question.
3. Exactly one option must be correct.
4. "correct" must be the 0-based integer index of the correct option in the "options" array (0, 1, 2, or 3).
5. Output MUST be a JSON object with a "questions" key containing the list of question objects. Example:
{
  "questions": [
    {
      "question": "What is ...?",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "correct": 0
    }
  ]
}
"""

QUIZ_USER_PROMPT = """Generate {num_questions} multiple-choice questions based on the following text.

Output MUST be valid JSON with a "questions" array:
{{
  "questions": [
    {{
      "question": "Question text here?",
      "options": ["Choice 1", "Choice 2", "Choice 3", "Choice 4"],
      "correct": 0
    }}
  ]
}}

Document Content:
\"\"\"
{document_text}
\"\"\"
"""
