import pyttsx3

AI_NAME = "Nova"

engine = pyttsx3.init()

engine.setProperty("rate", 170)
engine.setProperty("volume", 1.0)

print("🔊 Nova is speaking...")

engine.say("Hello Arpan. I am jarvis, your personal voice assistant.")
engine.runAndWait()

print("✅ Voice test completed.")