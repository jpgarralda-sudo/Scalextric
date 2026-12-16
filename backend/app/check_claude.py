"""Manual check of the real connection: python -m app.check_claude"""

from app.claude_client import ask_claude

if __name__ == "__main__":
    print(ask_claude("Responde solo con la palabra: conectado"))
