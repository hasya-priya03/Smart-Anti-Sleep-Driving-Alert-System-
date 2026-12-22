# Smart Anti-Sleep Driving Alert System

## Run (Python 3.10 or 3.11)
    python -m venv venv
    venv\Scripts\activate          # Mac/Linux: source venv/bin/activate
    pip install -r requirements.txt
    python main.py

Keys: `t` test alert, `c` recalibrate, `x` cancel alarm/reset, `q` quit.

## Family alerts
Without credentials it runs in demo mode and prints the alert. Set these as environment variables, in the same terminal.

Telegram (free): create a bot with @BotFather, have the family member message it, then open
`https://api.telegram.org/bot<TOKEN>/getUpdates` to find the chat id.
Set `TELEGRAM_TOKEN` and `TELEGRAM_CHAT_ID`.

SMS (Twilio): set `TWILIO_SID`, `TWILIO_TOKEN`, `TWILIO_FROM`, `FAMILY_PHONE`.
Trial accounts and SMS to Indian numbers have restrictions, so test early or use Telegram.

Optional: `DRIVER_LOCATION=lat,lon`. Otherwise location is a rough IP-based estimate, not GPS.

## How it works
Webcam -> MediaPipe face landmarks -> eye ratio (EAR), mouth ratio (MAR), head drop -> alarm -> family alert.

- Eyes closed 1.5 s or head dropped 1.5 s: alarm
- Eyes closed 5 s, or 3 drowsiness signs in 5 min: family alert (2 min cooldown)

## Demo script
1. Calibrate. 2. Blink normally (no alarm). 3. Yawn. 4. Close eyes for 2 s. 5. Keep them closed past 5 s.

## Limitations
A prototype, not a certified safety device. Dark cabins and sunglasses reduce accuracy. Never test by closing your eyes while driving.

## Future work
Infrared camera, phone GPS, trip dashboard, Raspberry Pi deployment.
