import speech_recognition as sr

recognizer = sr.Recognizer()

with sr.Microphone() as source:
    print("🎙️ Nova sun rahi hai...")
    recognizer.adjust_for_ambient_noise(source, duration=1)
    audio = recognizer.listen(source)

try:
    text = recognizer.recognize_google(audio, language="en-IN")
    print("🗣️ Tumne kaha:", text)

except sr.UnknownValueError:
    print("❌ Nova tumhari voice samajh nahi paayi.")

except sr.RequestError as e:
    print("❌ Speech service error:", e)