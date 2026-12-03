import os
import re
import json
import time
import asyncio
import threading
import subprocess
import webbrowser
import urllib.parse
from datetime import datetime, timedelta

import speech_recognition as sr
import ollama
import edge_tts


# ============================================================
# JARVIS CONFIG
# ============================================================

AI_NAME = "Jarvis"
OLLAMA_MODEL = "llama3.2"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Memory
MEMORY_DIR = os.path.join(BASE_DIR, "jarvis_memory")
PERMANENT_MEMORY_FILE = os.path.join(
    MEMORY_DIR, "permanent.json"
)
IMPORTANT_MEMORY_FILE = os.path.join(
    MEMORY_DIR, "important.json"
)
TEMPORARY_MEMORY_FILE = os.path.join(
    MEMORY_DIR, "temporary.json"
)

# Reminders
REMINDERS_FILE = os.path.join(
    BASE_DIR, "jarvis_reminders.json"
)

# Voice
HINDI_VOICE = "hi-IN-MadhurNeural"
ENGLISH_VOICE = "en-IN-PrabhatNeural"

VOICE_RATE = "+10%"
VOICE_VOLUME = "+0%"

WAKE_WORD = "jarvis"

# WhatsApp contacts
WHATSAPP_CONTACTS = {
    "arpan 2": "916265321248",
    "nitesh doble": "919479784826",
}


# ============================================================
# GLOBAL VARIABLES
# ============================================================

current_voice_process = None
voice_lock = threading.Lock()
interrupt_thread = None
interrupt_stop_event = threading.Event()

reminders = []
reminder_lock = threading.Lock()

running = True


# ============================================================
# MEMORY SYSTEM
# ============================================================

def setup_memory():

    os.makedirs(MEMORY_DIR, exist_ok=True)

    files = [
        PERMANENT_MEMORY_FILE,
        IMPORTANT_MEMORY_FILE,
        TEMPORARY_MEMORY_FILE
    ]

    for file_path in files:

        if not os.path.exists(file_path):

            with open(
                file_path,
                "w",
                encoding="utf-8"
            ) as f:

                json.dump(
                    {},
                    f,
                    indent=4,
                    ensure_ascii=False
                )


def load_memory(file_path):

    try:

        with open(
            file_path,
            "r",
            encoding="utf-8"
        ) as f:

            return json.load(f)

    except Exception:

        return {}


def save_memory(file_path, data):

    try:

        with open(
            file_path,
            "w",
            encoding="utf-8"
        ) as f:

            json.dump(
                data,
                f,
                indent=4,
                ensure_ascii=False
            )

    except Exception as e:

        print("Memory save error:", e)


def save_permanent_memory(key, value):

    data = load_memory(
        PERMANENT_MEMORY_FILE
    )

    data[key] = value

    save_memory(
        PERMANENT_MEMORY_FILE,
        data
    )


def save_important_memory(key, value):

    data = load_memory(
        IMPORTANT_MEMORY_FILE
    )

    data[key] = value

    save_memory(
        IMPORTANT_MEMORY_FILE,
        data
    )


def save_temporary_memory(key, value):

    data = load_memory(
        TEMPORARY_MEMORY_FILE
    )

    data[key] = value

    save_memory(
        TEMPORARY_MEMORY_FILE,
        data
    )


def delete_memory(key):

    key = key.lower()

    for file_path in [
        PERMANENT_MEMORY_FILE,
        IMPORTANT_MEMORY_FILE,
        TEMPORARY_MEMORY_FILE
    ]:

        data = load_memory(file_path)

        remove_keys = []

        for stored_key in data:

            if (
                key in stored_key.lower()
                or key in str(data[stored_key]).lower()
            ):

                remove_keys.append(stored_key)

        for stored_key in remove_keys:

            del data[stored_key]

        save_memory(
            file_path,
            data
        )


def get_all_memories():

    return {
        "permanent":
            load_memory(PERMANENT_MEMORY_FILE),

        "important":
            load_memory(IMPORTANT_MEMORY_FILE),

        "temporary":
            load_memory(TEMPORARY_MEMORY_FILE)
    }


def format_memory_for_ai():

    memories = get_all_memories()

    result = "\nSAVED USER MEMORY:\n"

    for category, data in memories.items():

        result += (
            f"\n{category.upper()} MEMORY:\n"
        )

        if data:

            for key, value in data.items():

                result += (
                    f"- {key}: {value}\n"
                )

        else:

            result += "- None\n"

    return result


# ============================================================
# VOICE SYSTEM
# ============================================================

def choose_voice(text):

    # Actual Hindi script
    if re.search(
        r"[\u0900-\u097F]",
        text
    ):

        return HINDI_VOICE

    # Common Hinglish words
    hinglish_words = [
        "hai",
        "hain",
        "ho",
        "hoga",
        "kya",
        "kaise",
        "kaisa",
        "kar",
        "karo",
        "karna",
        "mujhe",
        "aap",
        "tum",
        "mera",
        "meri",
        "mere",
        "acha",
        "achha",
        "batao",
        "btao",
        "kholo",
        "khol",
        "band",
        "chalu",
        "dekh",
        "sun",
        "abhi",
        "kyu",
        "kyon",
        "nahi",
        "nahin",
        "haan",
        "ha",
        "ji"
    ]

    words = re.findall(
        r"[a-zA-Z]+",
        text.lower()
    )

    hindi_count = 0

    for word in words:

        if word in hinglish_words:

            hindi_count += 1

    if hindi_count >= 1:

        return HINDI_VOICE

    return ENGLISH_VOICE


async def generate_voice(
    text,
    voice,
    filename
):

    communicator = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=VOICE_RATE,
        volume=VOICE_VOLUME
    )

    await communicator.save(filename)


def stop_speaking():

    global current_voice_process

    interrupt_stop_event.set()

    with voice_lock:

        if current_voice_process:

            try:

                current_voice_process.terminate()

            except Exception:

                pass

            current_voice_process = None


def play_audio_with_powershell(filename):

    """
    Windows MediaPlayer is used instead of pygame.
    It can play MP3 generated by Edge TTS.
    """

    global current_voice_process

    # PowerShell MediaPlayer script
    ps_script = f"""
Add-Type -AssemblyName PresentationCore

$player = New-Object System.Windows.Media.MediaPlayer
$player.Open([Uri]::new('{filename}'))

Start-Sleep -Milliseconds 700

$player.Play()

while ($player.Position -lt $player.NaturalDuration.TimeSpan)
{{
    Start-Sleep -Milliseconds 100
}}

$player.Close()
"""

    with voice_lock:

        current_voice_process = subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                ps_script
            ],
            creationflags=subprocess.CREATE_NO_WINDOW
        )

        process = current_voice_process

    try:

        process.wait()

    except Exception:

        pass

    finally:

        with voice_lock:

            if current_voice_process == process:

                current_voice_process = None


# ============================================================
# SPEECH INTERRUPT LISTENER
# ============================================================

def interrupt_listener():

    """
    While Jarvis is speaking, this thread listens for:
        Jarvis stop
        Jarvis ...
    
    If Jarvis is interrupted, the new command is placed
    in interrupted_command.
    """

    global interrupted_command

    recognizer = sr.Recognizer()

    recognizer.energy_threshold = 500
    recognizer.dynamic_energy_threshold = True
    recognizer.pause_threshold = 0.6
    recognizer.phrase_threshold = 0.3
    recognizer.non_speaking_duration = 0.3

    interrupted_command = ""

    try:

        with sr.Microphone() as source:

            while not interrupt_stop_event.is_set():

                try:

                    audio = recognizer.listen(
                        source,
                        timeout=0.5,
                        phrase_time_limit=5
                    )

                except sr.WaitTimeoutError:

                    continue

                except Exception:

                    continue

                if interrupt_stop_event.is_set():

                    break

                try:

                    text = recognizer.recognize_google(
                        audio,
                        language="en-IN"
                    )

                    text = text.lower().strip()

                    print(
                        f"\n[While speaking] {text}"
                    )

                    if WAKE_WORD in text:

                        command = text.replace(
                            WAKE_WORD,
                            "",
                            1
                        ).strip()

                        # Stop current speech
                        stop_speaking()

                        interrupted_command = command

                        break

                except Exception:

                    continue

    except Exception as e:

        print(
            "Interrupt listener error:",
            e
        )


def speak(text):

    global interrupt_thread
    global interrupted_command

    if not text:

        return ""

    print(
        f"\n{AI_NAME}: {text}"
    )

    interrupted_command = ""

    interrupt_stop_event.clear()

    filename = os.path.join(
        BASE_DIR,
        "jarvis_voice.mp3"
    )

    try:

        voice = choose_voice(text)

        # Generate MP3
        asyncio.run(
            generate_voice(
                text,
                voice,
                filename
            )
        )

        # Start interrupt listener
        interrupt_thread = threading.Thread(
            target=interrupt_listener,
            daemon=True
        )

        interrupt_thread.start()

        # Play voice
        play_audio_with_powershell(
            filename
        )

    except Exception as e:

        print(
            "Voice error:",
            e
        )

    finally:

        interrupt_stop_event.set()

        # Give listener a moment to stop
        time.sleep(0.05)

    return interrupted_command


# ============================================================
# SPEECH RECOGNITION
# ============================================================

recognizer = sr.Recognizer()

recognizer.energy_threshold = 350
recognizer.dynamic_energy_threshold = True
recognizer.pause_threshold = 0.8
recognizer.phrase_threshold = 0.3
recognizer.non_speaking_duration = 0.5


def listen(timeout=8):

    try:

        with sr.Microphone() as source:

            print(
                "\n🎤 Listening..."
            )

            # Small calibration
            recognizer.adjust_for_ambient_noise(
                source,
                duration=0.25
            )

            try:

                audio = recognizer.listen(
                    source,
                    timeout=timeout,
                    phrase_time_limit=12
                )

            except sr.WaitTimeoutError:

                return ""

        try:

            # Indian English recognition
            text = recognizer.recognize_google(
                audio,
                language="en-IN"
            )

            print(
                "You:",
                text
            )

            return text.lower().strip()

        except sr.UnknownValueError:

            print(
                "Could not understand speech."
            )

            return ""

        except sr.RequestError as e:

            print(
                "Speech recognition error:",
                e
            )

            return ""

    except Exception as e:

        print(
            "Microphone error:",
            e
        )

        return ""


# ============================================================
# REMINDERS
# ============================================================

def save_reminders():

    with reminder_lock:

        try:

            with open(
                REMINDERS_FILE,
                "w",
                encoding="utf-8"
            ) as f:

                json.dump(
                    reminders,
                    f,
                    indent=4,
                    ensure_ascii=False
                )

        except Exception as e:

            print(
                "Reminder save error:",
                e
            )


def load_reminders():

    global reminders

    if not os.path.exists(
        REMINDERS_FILE
    ):

        reminders = []

        return

    try:

        with open(
            REMINDERS_FILE,
            "r",
            encoding="utf-8"
        ) as f:

            reminders = json.load(f)

    except Exception:

        reminders = []


def add_reminder(
    message,
    remind_time
):

    reminder = {
        "message": message,
        "time": remind_time.isoformat(),
        "done": False
    }

    with reminder_lock:

        reminders.append(
            reminder
        )

    save_reminders()

    speak(
        "Okay. I will remind you at "
        + remind_time.strftime(
            "%I:%M %p"
        )
        + " to "
        + message
        + "."
    )


def reminder_worker():

    while True:

        now = datetime.now()

        changed = False

        with reminder_lock:

            for reminder in reminders:

                if reminder.get("done"):

                    continue

                try:

                    reminder_time = (
                        datetime.fromisoformat(
                            reminder["time"]
                        )
                    )

                    if now >= reminder_time:

                        reminder["done"] = True

                        changed = True

                        speak(
                            "Reminder. "
                            + reminder["message"]
                        )

                except Exception:

                    continue

        if changed:

            save_reminders()

        time.sleep(5)


def parse_reminder(command):

    # ----------------------------------------
    # AFTER X MINUTES/HOURS
    # ----------------------------------------

    match = re.search(
        r"after\s+(\d+)\s*"
        r"(minute|minutes|min|mins|hour|hours)",
        command
    )

    if match:

        amount = int(
            match.group(1)
        )

        unit = match.group(2)

        if "hour" in unit:

            remind_time = (
                datetime.now()
                + timedelta(hours=amount)
            )

        else:

            remind_time = (
                datetime.now()
                + timedelta(minutes=amount)
            )

        message_match = re.search(
            r"(?:to|for)\s+(.+)$",
            command
        )

        if message_match:

            message = (
                message_match
                .group(1)
                .strip()
            )

        else:

            message = "check your reminder"

        add_reminder(
            message,
            remind_time
        )

        return True

    # ----------------------------------------
    # AT TIME
    # ----------------------------------------

    match = re.search(
        r"(?:at|for)\s+"
        r"(\d{1,2})"
        r"(?::(\d{2}))?"
        r"\s*(am|pm)?",
        command
    )

    if match:

        hour = int(
            match.group(1)
        )

        minute = int(
            match.group(2) or 0
        )

        ampm = match.group(3)

        if ampm:

            if (
                ampm == "pm"
                and hour != 12
            ):

                hour += 12

            if (
                ampm == "am"
                and hour == 12
            ):

                hour = 0

        now = datetime.now()

        remind_time = now.replace(
            hour=hour,
            minute=minute,
            second=0,
            microsecond=0
        )

        if remind_time <= now:

            remind_time += timedelta(
                days=1
            )

        message_match = re.search(
            r"(?:to|for)\s+(.+)$",
            command
        )

        if message_match:

            message = (
                message_match
                .group(1)
                .strip()
            )

        else:

            message = "your reminder"

        add_reminder(
            message,
            remind_time
        )

        return True

    return False


# ============================================================
# MEMORY COMMANDS
# ============================================================

def memory_command(command):

    # WHAT DO YOU REMEMBER
    if (
        "what do you remember"
        in command
    ):

        memories = get_all_memories()

        total = sum(
            len(data)
            for data in memories.values()
        )

        if total == 0:

            speak(
                "I do not have any saved memories yet."
            )

            return True

        speak(
            f"I have {total} saved memories."
        )

        for category, data in memories.items():

            for key, value in data.items():

                speak(
                    f"{category} memory. "
                    f"{value}"
                )

        return True

    # PERMANENT
    if command.startswith(
        "remember permanently"
    ):

        content = command.replace(
            "remember permanently",
            "",
            1
        ).strip()

        if content:

            save_permanent_memory(
                content,
                content
            )

            speak(
                "I will remember that permanently."
            )

        return True

    # IMPORTANT
    if command.startswith(
        "remember as important"
    ):

        content = command.replace(
            "remember as important",
            "",
            1
        ).strip()

        if content:

            save_important_memory(
                content,
                content
            )

            speak(
                "I have saved that as important."
            )

        return True

    # TEMPORARY
    if command.startswith(
        "remember temporarily"
    ):

        content = command.replace(
            "remember temporarily",
            "",
            1
        ).strip()

        if content:

            save_temporary_memory(
                content,
                content
            )

            speak(
                "I will remember that temporarily."
            )

        return True

    # FORGET
    if command.startswith(
        "forget"
    ):

        content = command.replace(
            "forget",
            "",
            1
        ).strip()

        if content:

            delete_memory(
                content
            )

            speak(
                "Okay. I removed matching memories."
            )

        return True

    # SIMPLE REMEMBER
    if command.startswith(
        "remember"
    ):

        content = command.replace(
            "remember",
            "",
            1
        ).strip()

        if content:

            save_temporary_memory(
                content,
                content
            )

            speak(
                "I saved that as temporary memory."
            )

        return True

    return False


# ============================================================
# WHATSAPP
# ============================================================

def open_whatsapp():

    try:

        os.startfile(
            "whatsapp:"
        )

    except Exception:

        webbrowser.open(
            "https://web.whatsapp.com"
        )


def whatsapp_message(command):

    matched_contact = None
    phone = None

    for name, number in (
        WHATSAPP_CONTACTS.items()
    ):

        if name in command:

            matched_contact = name
            phone = number

            break

    if not matched_contact:

        speak(
            "I could not find that contact "
            "in my WhatsApp contact list."
        )

        return True

    # If message is already in command
    message_match = re.search(
        r"(?:message|msg|text)\s+"
        + re.escape(matched_contact)
        + r"\s+(.+)$",
        command
    )

    if message_match:

        message = (
            message_match
            .group(1)
            .strip()
        )

    else:

        speak(
            f"What message should I send "
            f"to {matched_contact}?"
        )

        message = listen(
            timeout=10
        )

        if not message:

            speak(
                "I did not hear the message."
            )

            return True

    # Confirmation
    speak(
        f"You want to send: {message}. "
        "Should I open it in WhatsApp?"
    )

    confirmation = listen(
        timeout=6
    )

    if not any(
        word in confirmation
        for word in [
            "yes",
            "haan",
            "ha",
            "send",
            "open"
        ]
    ):

        speak(
            "Okay. I cancelled it."
        )

        return True

    encoded_message = (
        urllib.parse.quote(message)
    )

    url = (
        "whatsapp://send?"
        f"phone={phone}"
        f"&text={encoded_message}"
    )

    try:

        os.startfile(url)

    except Exception:

        webbrowser.open(
            "https://wa.me/"
            f"{phone}?text={encoded_message}"
        )

    speak(
        "The message is ready in WhatsApp. "
        "Please press Send."
    )

    return True


# ============================================================
# YOUTUBE / MUSIC
# ============================================================

def open_youtube():

    webbrowser.open(
        "https://www.youtube.com"
    )

    speak(
        "Opening YouTube."
    )


def youtube_search(query):

    if not query:

        open_youtube()

        return

    url = (
        "https://www.youtube.com/results"
        "?search_query="
        + urllib.parse.quote(query)
    )

    webbrowser.open(url)

    speak(
        f"Searching YouTube for {query}."
    )


def play_music(command):

    query = re.sub(
        r"^(jarvis\s+)?play\s+",
        "",
        command,
        flags=re.IGNORECASE
    ).strip()

    if not query:

        speak(
            "What would you like me to play?"
        )

        query = listen(
            timeout=8
        )

    if query:

        youtube_search(
            query
        )

    return True


# ============================================================
# MEDIA CONTROLS
# ============================================================

def media_key(key):

    powershell = f"""
$wshell = New-Object -ComObject WScript.Shell
$wshell.SendKeys('{key}')
"""

    try:

        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                powershell
            ],
            capture_output=True
        )

    except Exception as e:

        print(
            "Media key error:",
            e
        )


# ============================================================
# PC CONTROLS
# ============================================================

def open_folder(folder):

    home = os.path.expanduser("~")

    folders = {

        "downloads":
            os.path.join(
                home,
                "Downloads"
            ),

        "desktop":
            os.path.join(
                home,
                "Desktop"
            ),

        "documents":
            os.path.join(
                home,
                "Documents"
            ),

        "pictures":
            os.path.join(
                home,
                "Pictures"
            ),

        "videos":
            os.path.join(
                home,
                "Videos"
            ),

        "music":
            os.path.join(
                home,
                "Music"
            )
    }

    path = folders.get(
        folder
    )

    if path and os.path.exists(path):

        os.startfile(path)

        speak(
            f"Opening {folder}."
        )

    else:

        speak(
            f"I could not find {folder}."
        )

    return True


def open_app(app):

    apps = {

        "notepad":
            "notepad.exe",

        "calculator":
            "calc.exe",

        "paint":
            "mspaint.exe",

        "chrome":
            "chrome.exe",

        "edge":
            "msedge.exe",

        "file explorer":
            "explorer.exe",

        "explorer":
            "explorer.exe"
    }

    executable = apps.get(
        app
    )

    if not executable:

        speak(
            f"I don't have a shortcut "
            f"for {app} yet."
        )

        return True

    try:

        subprocess.Popen(
            executable,
            shell=True
        )

        speak(
            f"Opening {app}."
        )

    except Exception as e:

        print(
            "App error:",
            e
        )

        speak(
            f"I could not open {app}."
        )

    return True


def take_screenshot():

    desktop = os.path.join(
        os.path.expanduser("~"),
        "Desktop"
    )

    filename = os.path.join(
        desktop,
        "Jarvis_Screenshot_"
        + datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )
        + ".png"
    )

    filename_ps = filename.replace(
        "'",
        "''"
    )

    powershell = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$screen = [System.Windows.Forms.Screen]::PrimaryScreen

$bitmap = New-Object System.Drawing.Bitmap(
    $screen.Bounds.Width,
    $screen.Bounds.Height
)

$graphics = [System.Drawing.Graphics]::FromImage(
    $bitmap
)

$graphics.CopyFromScreen(
    $screen.Bounds.Location,
    [System.Drawing.Point]::Empty,
    $screen.Bounds.Size
)

$bitmap.Save(
    '{filename_ps}',
    [System.Drawing.Imaging.ImageFormat]::Png
)

$graphics.Dispose()
$bitmap.Dispose()
"""

    try:

        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                powershell
            ],
            check=True,
            capture_output=True
        )

        speak(
            "Screenshot saved to your desktop."
        )

    except Exception as e:

        print(
            "Screenshot error:",
            e
        )

        speak(
            "I could not take the screenshot."
        )

    return True


def lock_pc():

    speak(
        "Locking your PC."
    )

    subprocess.run(
        [
            "rundll32.exe",
            "user32.dll,LockWorkStation"
        ]
    )

    return True


# ============================================================
# INTERNET SEARCH
# ============================================================

def internet_search(command):

    query = re.sub(
        r"^(search|google|look up)\s+",
        "",
        command,
        flags=re.IGNORECASE
    ).strip()

    if not query:

        speak(
            "What should I search for?"
        )

        query = listen(
            timeout=8
        )

    if query:

        url = (
            "https://www.google.com/search?q="
            + urllib.parse.quote(query)
        )

        webbrowser.open(url)

        speak(
            f"Searching the internet for {query}."
        )

    return True


# ============================================================
# OLLAMA AI
# ============================================================

def ask_ai(command):

    memory_context = (
        format_memory_for_ai()
    )

    system_prompt = f"""
You are {AI_NAME}, a personal desktop AI assistant.

You are running on the user's Windows laptop.

Reply naturally and conversationally.

The user understands Hindi, English and Hinglish.

If the user uses Hinglish, reply in simple Hinglish.

If the user uses Hindi, reply in simple Hindi.

If the user uses English, reply in English.

Keep normal answers SHORT and useful.

Do not unnecessarily give very long explanations.

Do not repeat the user's question.

If the user asks for detailed information,
then provide details.

{memory_context}
"""

    try:

        response = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": system_prompt
                },
                {
                    "role": "user",
                    "content": command
                }
            ]
        )

        answer = (
            response["message"]["content"]
        )

        interrupted = speak(
            answer
        )

        # If user interrupted Jarvis
        if interrupted:

            print(
                "\nJarvis interrupted by:"
                f" {interrupted}"
            )

            return process_command(
                interrupted
            )

        return True

    except Exception as e:

        print(
            "Ollama error:",
            e
        )

        speak(
            "I am having trouble connecting "
            "to my local AI."
        )

        return True


# ============================================================
# COMMAND PROCESSOR
# ============================================================

def process_command(command):

    global running

    command = command.lower().strip()

    if not command:

        return True

    print(
        "\nProcessing:",
        command
    )

    # --------------------------------------------------------
    # STOP
    # --------------------------------------------------------

    if command in [
        "stop",
        "stop jarvis",
        "jarvis stop",
        "quiet",
        "be quiet"
    ]:

        stop_speaking()

        return True

    # --------------------------------------------------------
    # OPEN YOUTUBE
    # --------------------------------------------------------

    if (
        command == "open youtube"
        or command == "youtube"
    ):

        open_youtube()

        return True

    # --------------------------------------------------------
    # YOUTUBE SEARCH
    # --------------------------------------------------------

    if (
        "youtube search" in command
        or command.startswith(
            "search youtube"
        )
    ):

        query = command

        query = query.replace(
            "youtube search",
            ""
        )

        query = query.replace(
            "search youtube",
            ""
        ).strip()

        youtube_search(
            query
        )

        return True

    # --------------------------------------------------------
    # PLAY MUSIC
    # --------------------------------------------------------

    if command.startswith(
        "play "
    ):

        return play_music(
            command
        )

    # --------------------------------------------------------
    # MEDIA
    # --------------------------------------------------------

    if (
        "pause music" in command
        or command == "pause"
    ):

        media_key(
            "{MEDIA_PLAY_PAUSE}"
        )

        return True

    if (
        "resume music" in command
        or command == "resume"
    ):

        media_key(
            "{MEDIA_PLAY_PAUSE}"
        )

        return True

    # --------------------------------------------------------
    # WHATSAPP
    # --------------------------------------------------------

    if (
        "whatsapp" in command
        and (
            "message" in command
            or "msg" in command
            or "text" in command
        )
    ):

        return whatsapp_message(
            command
        )

    if (
        command == "open whatsapp"
        or "open whatsapp" in command
    ):

        open_whatsapp()

        speak(
            "Opening WhatsApp."
        )

        return True

    # --------------------------------------------------------
    # MEMORY
    # --------------------------------------------------------

    if memory_command(
        command
    ):

        return True

    # --------------------------------------------------------
    # REMINDERS
    # --------------------------------------------------------

    if (
        "remind me" in command
        or "set an alarm" in command
        or command.startswith("alarm")
    ):

        if parse_reminder(
            command
        ):

            return True

        speak(
            "Tell me a time. "
            "For example, remind me after "
            "30 minutes to check my project."
        )

        return True

    # --------------------------------------------------------
    # FOLDERS
    # --------------------------------------------------------

    folders = [
        "downloads",
        "desktop",
        "documents",
        "pictures",
        "videos",
        "music"
    ]

    for folder in folders:

        if (
            f"open {folder}" in command
            or f"open my {folder}" in command
        ):

            return open_folder(
                folder
            )

    # --------------------------------------------------------
    # APPS
    # --------------------------------------------------------

    apps = [
        "notepad",
        "calculator",
        "paint",
        "chrome",
        "edge",
        "file explorer",
        "explorer"
    ]

    for app in apps:

        if (
            f"open {app}" in command
        ):

            return open_app(
                app
            )

    # --------------------------------------------------------
    # SCREENSHOT
    # --------------------------------------------------------

    if (
        "screenshot" in command
        or "screen shot" in command
    ):

        return take_screenshot()

    # --------------------------------------------------------
    # LOCK
    # --------------------------------------------------------

    if (
        "lock pc" in command
        or "lock computer" in command
        or "lock laptop" in command
    ):

        return lock_pc()

    # --------------------------------------------------------
    # INTERNET SEARCH
    # --------------------------------------------------------

    if (
        command.startswith("search ")
        or command.startswith("google ")
        or command.startswith("look up ")
    ):

        return internet_search(
            command
        )

    # --------------------------------------------------------
    # SHUTDOWN
    # --------------------------------------------------------

    if "shutdown" in command:

        speak(
            "Are you sure you want to "
            "shut down the computer?"
        )

        confirmation = listen(
            timeout=6
        )

        if any(
            x in confirmation
            for x in [
                "yes",
                "haan",
                "ha"
            ]
        ):

            subprocess.run(
                [
                    "shutdown",
                    "/s",
                    "/t",
                    "10"
                ]
            )

        else:

            speak(
                "Shutdown cancelled."
            )

        return True

    # --------------------------------------------------------
    # RESTART
    # --------------------------------------------------------

    if "restart" in command:

        speak(
            "Are you sure you want to "
            "restart the computer?"
        )

        confirmation = listen(
            timeout=6
        )

        if any(
            x in confirmation
            for x in [
                "yes",
                "haan",
                "ha"
            ]
        ):

            subprocess.run(
                [
                    "shutdown",
                    "/r",
                    "/t",
                    "10"
                ]
            )

        else:

            speak(
                "Restart cancelled."
            )

        return True

    # --------------------------------------------------------
    # EXIT
    # --------------------------------------------------------

    if command in [
        "exit",
        "quit",
        "close jarvis",
        "stop jarvis completely"
    ]:

        speak(
            "Okay. Goodbye."
        )

        running = False

        return False

    # --------------------------------------------------------
    # AI
    # --------------------------------------------------------

    return ask_ai(
        command
    )


# ============================================================
# MAIN
# ============================================================

def main():

    global running

    setup_memory()

    load_reminders()

    # Start reminder background thread
    reminder_thread = threading.Thread(
        target=reminder_worker,
        daemon=True
    )

    reminder_thread.start()

    # Startup voice
    speak(
        "Jarvis is online. "
        "How can I help you?"
    )

    while running:

        command = listen(
            timeout=10
        )

        if not command:

            continue

        # Wake word required
        if WAKE_WORD not in command:

            print(
                "Wake word not detected."
            )

            continue

        # Remove wake word
        command = command.replace(
            WAKE_WORD,
            "",
            1
        ).strip()

        # Only "Jarvis"
        if not command:

            speak(
                "Yes. I am listening."
            )

            command = listen(
                timeout=8
            )

            if not command:

                continue

        # Process
        process_command(
            command
        )

    stop_speaking()

    print(
        "\nJarvis stopped."
    )


# ============================================================
# START JARVIS
# ============================================================

if __name__ == "__main__":

    try:

        main()

    except KeyboardInterrupt:

        print(
            "\nJarvis stopped by keyboard."
        )

        stop_speaking()

    except Exception as e:

        print(
            "\nJARVIS ERROR:"
        )

        print(
            e
        )

        stop_speaking()