from openai import OpenAI
from getpass import getpass

client = OpenAI(
    base_url="https://llms.deeptalk.id/v1",
    api_key=getpass("Masukkan DeepTalk API Key: "),
    timeout=300,
    max_retries=2
)

# Untuk ganti model ke Gemma 4 31B, cukup ubah menjadi: model="gemma4-31b"
response = client.chat.completions.create(
    model="qwen4-35b",
    messages=[
        {
            "role": "system",
            "content": "You are an expert in Quranic studies and knowledge graph construction."
        },
        {
            "role": "user",
            "content": "Explain the concept of knowledge graph construction from Quranic Tafsir."
        }
    ],
    temperature=0.1,
    max_tokens=2048
)

print("Model:", response.model)
print("Response:", response.choices[0].message.content)

print("\nToken Usage:")
print("Input Tokens:", response.usage.prompt_tokens)
print("Output Tokens:", response.usage.completion_tokens)
print("Total Tokens:", response.usage.total_tokens)
