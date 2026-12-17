import json
import time
from openai import OpenAI
from getpass import getpass

client = OpenAI(
    base_url="https://llms.deeptalk.id/v1",
    api_key=getpass("Masukkan DeepTalk API Key: "),
    timeout=300,
    max_retries=2
)

system_prompt = """
You are an expert in Quranic studies, information
extraction, and knowledge graph construction.

Extract semantic relationships exclusively from
the provided Quranic Tafsir passage.

Requirements:
1. Identify meaningful entities.
2. Identify relationships between entities.
3. Generate subject-predicate-object triples.
4. Provide exact textual evidence for each triple.
5. Preserve the Quranic verse and Tafsir references.
6. Do not introduce unsupported information.
7. Do not use external knowledge.
8. Return valid JSON only, without Markdown.

Output schema:
{
    "surah": "",
    "ayah": "",
    "tafsir_source": "",
    "triples": [
        {
            "subject": "",
            "subject_type": "",
            "predicate": "",
            "object": "",
            "object_type": "",
            "evidence": ""
        }
    ]
}
"""

tafsir_data = {
    "surah": "Al-Fatihah",
    "ayah": 2,
    "tafsir_source": "Masukkan nama kitab tafsir",
    "tafsir_text": """
    Masukkan teks asli tafsir yang akan diproses
    pada bagian ini.
    """
}

models = [
    "qwen4-35b",
    "gemma4-31b"
]

for model in models:

    print("\nProcessing with:", model)

    start = time.perf_counter()

    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": json.dumps(
                    tafsir_data,
                    ensure_ascii=False
                )
            }
        ],
        temperature=0.1,
        max_tokens=4096
    )

    elapsed = time.perf_counter() - start

    output = response.choices[0].message.content

    result = {
        "model": model,
        "source": tafsir_data,
        "output": output,
        "latency_seconds": round(elapsed, 3),
        "usage": {
            "input_tokens": response.usage.prompt_tokens,
            "output_tokens": response.usage.completion_tokens,
            "total_tokens": response.usage.total_tokens
        }
    }

    filename = f"kg_result_{model}.json"

    with open(filename, "w", encoding="utf-8") as file:
        json.dump(
            result,
            file,
            ensure_ascii=False,
            indent=4
        )

    print("Output:", output)
    print("Latency:", round(elapsed, 3), "seconds")
    print("Total tokens:", response.usage.total_tokens)
    print("Saved to:", filename)
