import subprocess

def speak(text):
    print("Nova:", text)

    safe_text = text.replace("'", "''")

    command = (
        "Add-Type -AssemblyName System.Speech; "
        "$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$speaker.Speak('{safe_text}');"
    )

    subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        capture_output=True,
        text=True
    )


speak("This is voice test number one.")
speak("This is voice test number two.")
speak("This is voice test number three.")

print("Voice test finished.")