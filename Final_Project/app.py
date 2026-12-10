from flask import Flask, render_template, Response, jsonify, request, session, redirect, url_for
import cv2
import mediapipe as mp
import pickle
import pandas as pd
import numpy as np
import base64
import json
import re
from collections import deque, Counter

# ==========================================
# 1. CONFIGURATION & SETUP
# ==========================================
SINGLE_MODEL_FILE = "segmented_hand_pose_model.pkl"
DOUBLE_MODEL_FILE = "double_hand_model.pkl"
DATA_FILE = "mudra_data_final.json"

STABILITY_FRAMES = 8        
CONFIDENCE_THRESHOLD = 0.5  
DETECTION_CONFIDENCE = 0.3 
TRACKING_CONFIDENCE = 0.5

app = Flask(__name__)
app.secret_key = "flask_key"  # REQUIRED for sessions to work
# GLOBAL STATE
state = {
    "prediction": "Show Hand",
    "confidence": 0.0,
    "final_result": None,
    "details": {},
    "mode": "None"
}

# --- LOAD RESOURCES ---
models = {}
try:
    with open(SINGLE_MODEL_FILE, 'rb') as f: models['single'] = pickle.load(f)
    print("✅ Single Model Loaded")
except: print(f"⚠️ {SINGLE_MODEL_FILE} missing")

try:
    with open(DOUBLE_MODEL_FILE, 'rb') as f: models['double'] = pickle.load(f)
    print("✅ Double Model Loaded")
except: print(f"⚠️ {DOUBLE_MODEL_FILE} missing")

mudra_db = {}
try:
    with open(DATA_FILE, 'r') as f: mudra_db = json.load(f)
    print(f"✅ Database loaded: {len(mudra_db)} entries")
except: print("⚠️ mudra_data.json missing")

try:
    mp_hands = mp.solutions.hands
    mp_drawing = mp.solutions.drawing_utils
except AttributeError:
    class MockHands:
        class Hands:
            def __init__(self, *args, **kwargs): pass
            def __enter__(self): return self
            def __exit__(self, exc_type, exc_val, exc_tb): pass
            def process(self, image):
                class MockResult:
                    multi_hand_landmarks = None
                return MockResult()
        HAND_CONNECTIONS = frozenset()
    class MockDrawingUtils:
        def draw_landmarks(self, *args, **kwargs): pass
    mp_hands = MockHands()
    mp_drawing = MockDrawingUtils()
history_deque = deque(maxlen=STABILITY_FRAMES)

# ==========================================
# 2. HELPER FUNCTIONS (Your Logic)
# ==========================================
def get_clean_name(raw_name): return re.split(r'[\(_]', raw_name)[0].strip()

def calc_angle(a, b, c):
    a = np.array([a.x, a.y]); b = np.array([b.x, b.y]); c = np.array([c.x, c.y])
    radians = np.arctan2(c[1]-b[1], c[0]-b[0]) - np.arctan2(a[1]-b[1], a[0]-b[0])
    angle = np.abs(radians*180.0/np.pi)
    if angle > 180.0: angle = 360 - angle
    return angle

def extract_angles(lm):
    angles = []
    angles.append(calc_angle(lm[1], lm[2], lm[3])); angles.append(calc_angle(lm[2], lm[3], lm[4]))
    angles.append(calc_angle(lm[0], lm[5], lm[6])); angles.append(calc_angle(lm[5], lm[6], lm[7]))
    angles.append(calc_angle(lm[0], lm[9], lm[10])); angles.append(calc_angle(lm[9], lm[10], lm[11]))
    angles.append(calc_angle(lm[0], lm[13], lm[14])); angles.append(calc_angle(lm[13], lm[14], lm[15]))
    angles.append(calc_angle(lm[0], lm[17], lm[18])); angles.append(calc_angle(lm[17], lm[18], lm[19]))
    angles.append(calc_angle(lm[4], lm[0], lm[8])); angles.append(calc_angle(lm[8], lm[0], lm[12]))
    angles.append(calc_angle(lm[12], lm[0], lm[16])); angles.append(calc_angle(lm[16], lm[0], lm[20])) 
    return angles

def predict_from_landmarks(multi_hand_landmarks):
    num_hands = len(multi_hand_landmarks)
    pred_name, conf, mode = None, 0.0, "None"
    try:
        if num_hands == 1 and 'single' in models:
            angles = extract_angles(multi_hand_landmarks[0].landmark)
            df = pd.DataFrame([angles], columns=[f'angle_{i}' for i in range(14)])
            pred_name = models['single'].predict(df)[0]
            conf = models['single'].predict_proba(df).max() * 100
            mode = "Single"
        elif num_hands == 2 and 'double' in models:
            h1 = extract_angles(multi_hand_landmarks[0].landmark)
            h2 = extract_angles(multi_hand_landmarks[1].landmark)
            cols = [f'A_angle_{i}' for i in range(14)] + [f'B_angle_{i}' for i in range(14)]
            # Permutation check
            df1 = pd.DataFrame([h1 + h2], columns=cols)
            p1 = models['double'].predict_proba(df1).max()
            pred1 = models['double'].predict(df1)[0]
            df2 = pd.DataFrame([h2 + h1], columns=cols)
            p2 = models['double'].predict_proba(df2).max()
            pred2 = models['double'].predict(df2)[0]
            if p1 > p2: pred_name, conf = pred1, p1 * 100
            else: pred_name, conf = pred2, p2 * 100
            mode = "Double"
    except: pass
    return pred_name, conf, mode

def get_details(name):
    default = {
        "meaning": "-", "description": "-", "uses": "-",
        "medic_uses": "-", "category": "Unknown", "difficulty": "-", "related": "-"
    }
    return mudra_db.get(name, default)

def generate_frames():
    global state
    cap = cv2.VideoCapture(0)
    with mp_hands.Hands(model_complexity=1, min_detection_confidence=DETECTION_CONFIDENCE, min_tracking_confidence=TRACKING_CONFIDENCE, max_num_hands=2) as hands:
        while True:
            if state["final_result"] is not None: 
                # Keep yielding the last frame if result is frozen, or just break
                # For smooth UI, we usually continue stream but stop processing
                pass 
            
            success, frame = cap.read()
            if not success: break
            
            # 1. Flip & Convert
            frame = cv2.flip(frame, 1)
            image_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # 2. Process
            results = hands.process(image_rgb)
            
            if results.multi_hand_landmarks:
                for hand_landmarks in results.multi_hand_landmarks:
                    mp_drawing.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)
                
                # Only predict if we haven't locked a final result yet
                if state["final_result"] is None:
                    pred, conf, mode = predict_from_landmarks(results.multi_hand_landmarks)
                    
                    if pred:
                        history_deque.append(pred)
                        if len(history_deque) == STABILITY_FRAMES:
                            most_common = Counter(history_deque).most_common(1)[0]
                            raw_name = most_common[0]
                            consistency = most_common[1] / STABILITY_FRAMES
                            clean_name = get_clean_name(raw_name)
                            
                            state["prediction"] = clean_name
                            state["confidence"] = round(consistency * 100, 1)
                            state["mode"] = mode
                            
                            if consistency >= CONFIDENCE_THRESHOLD:
                                state["final_result"] = clean_name
                                state["details"] = get_details(clean_name)
            else:
                if state["final_result"] is None:
                    state["prediction"] = "Show Hand"
                    state["confidence"] = 0.0
                    history_deque.clear()

            ret, buffer = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n' b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
    cap.release()

# ==========================================
# 3. ROUTES (The Navigation System)
# ==========================================

@app.route('/')
def index():
    return render_template('landing.html')

# UPDATED: Handle Login POST request to save session
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        # 1. Get data from the form (inputs must have name="username" and name="uid")
        user_name = request.form.get('username')
        user_id = request.form.get('uid') 
        
        # 2. Save to Flask Session (Server Memory)
        session['username'] = user_name
        session['uid'] = user_id
        
        # 3. Go to dashboard
        return redirect(url_for('dashboard'))
        
    return render_template('login.html')

@app.route('/register')
def register():
    return render_template('register.html')

# UPDATED: Pass session data to the template
@app.route('/dashboard')
def dashboard():
    # Retrieve from session, default to None if not logged in
    name = session.get('username')
    uid = session.get('uid')
    return render_template('dashboard.html', username=name, uid=uid)

@app.route('/recognition')
def recognition():
    return render_template('mudra.html')

@app.route('/dictionary')
def dictionary():
    return render_template('dictionary.html')

# UPDATED: Pass session data to the template
@app.route('/learn')
def learn():
    # Retrieve from session
    name = session.get('username')
    uid = session.get('uid')
    return render_template('learn.html', username=name, uid=uid)
# ==========================================
# 4. API ENDPOINTS
# ==========================================

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/status')
def status():
    return jsonify(state)

@app.route('/reset')
def reset():
    global state, history_deque
    state["final_result"] = None
    state["prediction"] = "Show Hand"
    state["confidence"] = 0.0
    state["mode"] = "None"
    state["details"] = {}
    history_deque.clear()
    return jsonify({"status": "reset"})

@app.route('/upload', methods=['POST'])
def upload_image():
    file = request.files['image']
    if not file: return jsonify({"error": "No file"})
    npimg = np.frombuffer(file.read(), np.uint8)
    original_frame = cv2.imdecode(npimg, cv2.IMREAD_COLOR)
    
    h, w, _ = original_frame.shape
    if w > 800:
        scale = 800 / w
        original_frame = cv2.resize(original_frame, (int(w*scale), int(h*scale)))

    best_pred, best_conf, best_img, best_details = "No Hands", 0.0, original_frame, {}

    for img in [original_frame, cv2.flip(original_frame, 1)]:
        with mp_hands.Hands(static_image_mode=True, max_num_hands=2, min_detection_confidence=0.4) as hands:
            res = hands.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            if res.multi_hand_landmarks:
                annotated = img.copy()
                for lm in res.multi_hand_landmarks: mp_drawing.draw_landmarks(annotated, lm, mp_hands.HAND_CONNECTIONS)
                
                pred, conf, _ = predict_from_landmarks(res.multi_hand_landmarks)
                
                if pred and conf > best_conf:
                    best_pred = get_clean_name(pred)
                    best_conf = conf
                    best_img = annotated
                    best_details = get_details(best_pred)

    _, buffer = cv2.imencode('.jpg', best_img)
    img_str = base64.b64encode(buffer).decode('utf-8')
    return jsonify({ "prediction": best_pred, "confidence": round(best_conf, 1), "image": img_str, "details": best_details })

if __name__ == "__main__":
    app.run(debug=True, port=5000)