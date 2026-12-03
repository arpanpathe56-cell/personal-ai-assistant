import speech_recognition as sr

recognizer = sr.Recognizer()

print("🎙️ Microphone test starting...")
print("5 seconds ke andar bolna shuru karo.")

with sr.Microphone() as source:
    recognizer.adjust_for_ambient_noise(source, duration=1)

    print("🎤 Bolo...")
    audio = recognizer.listen(source, timeout=5, phrase_time_limit=8)

print("🔄 Tumhari voice process ho rahi hai...")

try:
    text = recognizer.recognize_google(audio, language="en-IN")
    print("✅ Maine suna:", text)

except sr.UnknownValueError:
    print("❌ Voice samajh nahi aayi.")

except sr.RequestError as e:
    print("❌ Speech recognition service error:", e)