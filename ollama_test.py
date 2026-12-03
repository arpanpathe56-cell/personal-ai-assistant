import ollama
import subprocess


def speak(text):
    print("Nova:", text)

    safe_text = text.replace("'", "''")

    command = (
        "Add-Type -AssemblyName System.Speech; "
        "$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$speaker.Speak('{safe_text}'); "
        "$speaker.Dispose();"
    )

    subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        capture_output=True,
        text=True
    )


response = ollama.chat(
    model="llama3.2",
    messages=[
        {
            "role": "user",
            "content": "Explain Python in two simple sentences."
        }
    ]
)

answer = response["message"]["content"]

speak(answer)