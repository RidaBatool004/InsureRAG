import os

from dotenv import load_dotenv
from groq import Groq


load_dotenv()

api_key = os.getenv("GROQ_API_KEY")
model = os.getenv(
    "GROQ_MODEL",
    "openai/gpt-oss-20b"
)

if not api_key:
    raise RuntimeError(
        "GROQ_API_KEY is missing"
    )

client = Groq(
    api_key=api_key,
    timeout=30,
    max_retries=2
)

print("Available Groq models:")

models = client.models.list().data

for item in models:
    print(item.id)

available_models = {
    item.id for item in models
}

assert model in available_models, (
    f"Selected model unavailable: {model}"
)

print("\nTesting model:", model)

response = client.chat.completions.create(
    model=model,
    messages=[
        {
            "role": "user",
            "content": (
                "Explain Retrieval-Augmented "
                "Generation in one sentence."
            )
        }
    ],
    max_completion_tokens=512
)

print("\nResponse:")

print(
    response.choices[0].message.content
)

print("\nToken usage:")

print(response.usage)

print("\nGroq API test passed.")