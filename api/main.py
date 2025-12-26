from openai import OpenAI
import os
from dotenv import load_dotenv

# -------------------- Setup --------------------
load_dotenv()
client = OpenAI(
    base_url="https://api.gapgpt.app/v1",
    api_key=os.getenv("OPENAI_API_KEY")
)


def evaluate_writing(writing_questions, writing_answers):


    # -------------------- Build Tasks Text Dynamically --------------------
    tasks_text = ""
    for i in range(len(writing_questions)):
        tasks_text += f"Task {i+1}\nQuestion: {writing_questions[i]}\nAnswer: {writing_answers[i]}\n\n"

    # -------------------- Prompt --------------------
    prompt = f"""
    You are a certified English writing examiner following CEFR standards.
    
    A learner completed {len(writing_answers)} writing tasks.
    Each task has a specific question and an answer.
    
    Score the overall writing from 0 to 100 using weighted criteria:
    
    - Task 1 (50 words): 30%
    - Task 2 (30 words): 20%
    - Task 3 (20 words): 15%
    - Task 4 (20 words): 15%
    - Task 5 (20 words): 20%
    
    Evaluate how well each answer responds to its question.
    Consider grammar, vocabulary, coherence, task completion, and naturalness.
    Be strict and consistent.
    
    IMPORTANT:
    Return ONLY a single number between 0 and 100.
    No text. No explanation.
    
    Tasks:
    {tasks_text}
    """

    # -------------------- API Call --------------------
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}]
    )

    writing_score = float(response.choices[0].message.content.strip())

    # -------------------- CEFR Level --------------------
    def cefr_level(score: float) -> str:
        if score <= 25:
            return "A1"
        elif score <= 40:
            return "A2"
        elif score <= 60:
            return "B1"
        elif score <= 75:
            return "B2"
        elif score <= 90:
            return "C1"
        return "C2"

    return writing_score, cefr_level(writing_score)