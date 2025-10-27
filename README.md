# Sign Language Recognition App

This is a real-time sign language recognition app built with Streamlit, OpenCV, and MediaPipe.

## 🚀 How to Run

1.  **Clone the repository:**
  
    

2.  **Create and activate a virtual environment:**
    ```bash
    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    ```

3.  **Install dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

4.  **Download the Model:**
    * Create a folder in the project root named `model`.
    * Download the `gesture_recognizer.task` file from [this link](https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task).
    * Place the downloaded `gesture_recognizer.task` file inside the `model/` folder.

5.  **Run the app:**
    ```bash
    streamlit run app.py
    ```
