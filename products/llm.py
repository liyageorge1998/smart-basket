import os
from openai import OpenAI

# Initialize Groq client (OpenAI compatible)
client = OpenAI(
    api_key=os.getenv("GROQ_API_KEY"),
    base_url="https://api.groq.com/openai/v1"
)


def extract_items(prompt: str):
    """
    Extract grocery items from user prompt using Groq LLM
    Returns: list[str]
    """

    completion = client.chat.completions.create(
        model="llama-3.1-8b-instant",   # Free + fast
        messages=[
            {
                "role": "system",
                "content": (
                    "Extract grocery or shopping items from the user prompt. "
                    "Return ONLY a comma-separated list of items. "
                    "No quantities, no extra text."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        temperature=0,
    )

    text = completion.choices[0].message.content.strip()

    # Convert to Python list
    items = [i.strip().lower() for i in text.split(",") if i.strip()]

    return items