"""Smart Anti-Sleep Driving Alert System. Keys: q quit, c recalibrate, x cancel/reset alert, t test alert."""
import os, time, threading
from collections import deque
import cv2, numpy as np, pygame, requests
import mediapipe as mp

# ---- settings ----
CAMERA = 0
EYES_CLOSED_SEC = 1.5   # alarm after eyes stay shut this long
SOS_AFTER_SEC = 5.0     # family alert if shut this long
YAWN_SEC = 1.5
NOD_SEC = 1.5
EVENT_LIMIT, EVENT_WINDOW = 3, 300  # 3 drowsy events in 5 min -> family alert
SOS_COOLDOWN = 120
CALIBRATE_SEC = 3

LEFT = [33, 160, 158, 133, 153, 144]
RIGHT = [362, 385, 387, 263, 373, 380]

def make_alarm():
    pygame.mixer.init(44100, -16, 1)
    t = np.linspace(0, 0.5, 22050, False)
    wave = (np.sin(2 * np.pi * 1500 * t) * (t % 0.25 < 0.15) * 32000).astype(np.int16)
    channels = pygame.mixer.get_init()[2]
    if channels > 1:
        wave = np.column_stack([wave] * channels)
    return pygame.sndarray.make_sound(np.ascontiguousarray(wave))

def location():
    fixed = os.getenv("DRIVER_LOCATION")  # "lat,lon"
    if fixed:
        return f"https://maps.google.com/?q={fixed}"
    try:
        loc = requests.get("https://ipinfo.io/json", timeout=5).json()["loc"]
        return f"https://maps.google.com/?q={loc} (approximate, from IP)"
    except Exception:
        return "location unavailable"

status = "Alerts ready"

def send_alert(reason):
    global status
    msg = f"DROWSY DRIVER ALERT: {reason}. Please call now. {location()}"
    results = []
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    sid, key = os.getenv("TWILIO_SID"), os.getenv("TWILIO_TOKEN")
    try:
        if token and chat:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                              data={"chat_id": chat, "text": msg}, timeout=10)
            results.append("Telegram sent" if r.ok else f"Telegram failed {r.status_code}")
    except requests.RequestException:
        results.append("Telegram network error")
    try:
        if sid and key:
            r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                              auth=(sid, key), timeout=10,
                              data={"From": os.getenv("TWILIO_FROM"), "To": os.getenv("FAMILY_PHONE"), "Body": msg})
            results.append("SMS accepted" if r.ok else f"SMS failed {r.status_code}")
    except requests.RequestException:
        results.append("SMS network error")
    status = ", ".join(results) or "DEMO MODE: alert printed in terminal"
    print(msg, "|", status)

def dist(a, b):
    return np.linalg.norm(a - b)

def ear(p, i):
    a, b, c, d, e, f = (p[k] for k in i)
    return (dist(b, f) + dist(c, e)) / (2 * dist(a, d) + 1e-6)

class Timer:
    """Seconds a condition has been continuously true."""
    start = None
    def update(self, on, now):
        self.start = (self.start or now) if on else None
        return now - self.start if on else 0

def main():
    alarm = make_alarm()
    cap = cv2.VideoCapture(CAMERA)
    if not cap.isOpened():
        raise SystemExit("Camera not found. Change CAMERA in main.py.")
    mesh = mp.solutions.face_mesh.FaceMesh(max_num_faces=1, refine_landmarks=True)
    eyes, yawn, nod = Timer(), Timer(), Timer()
    events, samples = deque(), []
    base, cal_start, last_sos = None, None, 0
    playing = in_event = yawned = False

    def sos(reason, force=False):
        nonlocal last_sos
        if force or time.time() - last_sos > SOS_COOLDOWN:
            last_sos = time.time()
            threading.Thread(target=send_alert, args=(reason,), daemon=True).start()

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.flip(frame, 1)
        h, w = frame.shape[:2]
        res = mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        now = time.time()
        text, color, danger = "NO FACE", (0, 165, 255), False

        if res.multi_face_landmarks:
            p = np.array([(l.x * w, l.y * h) for l in res.multi_face_landmarks[0].landmark])
            e = (ear(p, LEFT) + ear(p, RIGHT)) / 2
            mar = dist(p[13], p[14]) / (dist(p[78], p[308]) + 1e-6)
            # nose position between forehead and chin rises as the head drops
            pitch = (p[1][1] - p[10][1]) / (p[152][1] - p[10][1] + 1e-6)

            if base is None:
                cal_start = cal_start or now
                samples.append((e, pitch))
                text = "CALIBRATING: look ahead, eyes open"
                if now - cal_start >= CALIBRATE_SEC:
                    base = np.median(samples, axis=0)
            else:
                closed = eyes.update(e < base[0] * 0.72, now)
                yawning = yawn.update(mar > 0.6, now)
                nodding = nod.update(pitch > base[1] + 0.08, now)
                danger = closed >= EYES_CLOSED_SEC or nodding >= NOD_SEC
                if yawning >= YAWN_SEC and not yawned:
                    yawned = True
                    events.append(now)
                elif yawning == 0:
                    yawned = False
                if closed >= SOS_AFTER_SEC:
                    sos("eyes closed for several seconds")
                text, color = ("WAKE UP!", (0, 0, 255)) if danger else ("AWAKE", (0, 200, 0))
                if yawned and not danger:
                    text, color = "YAWNING: take a break", (0, 165, 255)
                cv2.putText(frame, f"EAR {e:.2f}  MAR {mar:.2f}", (10, h - 45), 0, 0.6, (255, 255, 255), 2)
        else:
            danger = in_event  # keep alarming if the head drops out of view
            if danger and eyes.start and now - eyes.start >= SOS_AFTER_SEC:
                sos("driver unresponsive, face out of view")
            if not danger:
                eyes.start = yawn.start = nod.start = None

        if danger and not in_event:
            events.append(now)
        in_event = danger
        while events and now - events[0] > EVENT_WINDOW:
            events.popleft()
        if len(events) >= EVENT_LIMIT:
            sos(f"{len(events)} drowsiness signs in 5 minutes")

        if danger and not playing:
            alarm.play(-1)
        elif not danger and playing:
            alarm.stop()
        playing = danger

        cv2.rectangle(frame, (0, 0), (w, 50), color, -1)
        cv2.putText(frame, text, (10, 34), 0, 0.8, (255, 255, 255), 2)
        cv2.putText(frame, f"Events: {len(events)} | {status}", (10, h - 15), 0, 0.5, (255, 255, 255), 1)
        cv2.imshow("Anti-Sleep Alert", frame)

        k = cv2.waitKey(1) & 0xFF
        if k == ord("q"):
            break
        if k == ord("t"):
            sos("test alert (demo)", force=True)
        if k in (ord("c"), ord("x")):
            alarm.stop()
            events.clear()
            playing = in_event = False
            eyes.start = yawn.start = nod.start = None
            if k == ord("c"):
                base, cal_start = None, None
                samples.clear()

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
