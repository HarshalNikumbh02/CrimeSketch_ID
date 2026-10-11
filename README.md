# CrimeSketch-ID 🔍

### AI-Powered Facial Sketch Similarity Search & Real-Time Webcam Detection

CrimeSketch-ID is an academic project that demonstrates facial sketch-to-image similarity search and real-time face detection using a laptop webcam. It combines computer vision, machine learning, and web technologies to detect faces, extract facial features, compare images against a reference database, and rank potential similarity matches.

The system uses **YOLO for live camera face detection**, Django for the backend, Bootstrap 5 for the user interface, and MongoDB for storing candidate records and search history.

> **Disclaimer:** CrimeSketch-ID is an academic demonstration project. Face detection and similarity scores do not establish a person's identity, criminal involvement, or guilt. Results must not be treated as definitive identification or evidence of criminal activity.

---

## 🚀 Features

- **Facial Sketch Search:** Upload a facial sketch or image for similarity searching.
- **YOLO-Based Live Detection:** Detect faces in a live webcam feed using a YOLO-based model.
- **Multi-Face Detection:** Detect multiple faces within the camera frame, depending on the model and configuration.
- **Image Preprocessing:** Prepare images for feature extraction and matching.
- **Feature Extraction:** Generate numerical feature representations using the configured feature-extraction method.
- **Similarity Matching:** Compare extracted features against reference candidates.
- **Candidate Ranking:** Display the top matching candidates based on calculated similarity or distance.
- **Candidate Management:** Manage reference candidate information and images.
- **Search History:** Maintain records of previous searches and their results.
- **Dashboard:** View project statistics and recent activity.
- **Analytics and Evaluation:** Provide search statistics and evaluation metrics where supported by the implementation.
- **Responsive Interface:** Use the application on desktop and compatible mobile browsers.

*Note: The exact availability of each feature depends on the current implementation and configured ML models.*

---

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core programming language |
| Django | Backend framework and server-side rendering |
| Bootstrap 5 | Responsive user interface |
| HTML5 & CSS3 | Web page structure and styling |
| JavaScript | Webcam interaction and asynchronous requests |
| YOLO | Live camera object/face detection, using a suitable face-trained model |
| OpenCV | Image processing and computer-vision operations |
| NumPy | Numerical operations and feature-vector processing |
| scikit-learn | Similarity calculations or evaluation utilities, where used |
| PyTorch | Model inference, if required by the configured model |
| MongoDB | Candidate data, search history, and application records |
| PyMongo | Python integration with MongoDB |

---

## 🏗️ System Architecture

```text
                  User
                   |
                   v
          Django + Bootstrap UI
                   |
          +--------+--------+
          |                 |
          v                 v
    Sketch / Image      Live Webcam
       Upload               |
          |                 v
          |          YOLO Face Detection
          |                 |
          v                 v
      Face Detection   Face Cropping
          |                 |
          +--------+--------+
                   |
                   v
            Image Preprocessing
                   |
                   v
             Feature Extraction
                   |
                   v
          Similarity / Distance
               Calculation
                   |
                   v
            Candidate Ranking
                   |
                   v
            Results Dashboard
                   |
                   v
             MongoDB Storage
```

**Important:** YOLO performs face detection only when configured with a model trained to detect faces. Detection and facial identity matching are separate tasks; a YOLO bounding box alone does not identify a person.

---

## ⚙️ How It Works

### 1. Sketch or Image Search

1. The user uploads a supported image.
2. The application validates and preprocesses it.
3. The configured detector locates the face.
4. The feature-extraction component generates a numerical representation.
5. The matching engine compares it with available reference features.
6. The application ranks candidates and displays the results.

### 2. Live Webcam Detection

1. The user opens the live camera page.
2. The browser requests permission to access the webcam.
3. The application captures frames from the camera.
4. The configured YOLO model detects faces in the frames.
5. Bounding boxes are displayed around detected faces.
6. When analysis is requested, detected faces can be processed for feature extraction and reference matching, if those components are configured.
7. The interface displays the resulting candidate rankings.

### 3. Similarity Search

The matching engine can use numerical distance or similarity metrics, such as:

- **Euclidean distance:** Measures the distance between feature vectors.
- **Cosine similarity:** Measures the directional similarity between feature vectors.

The selected metric and feature-extraction model determine how results should be interpreted. A similarity percentage is not automatically the probability that two images depict the same person.

---

## 📋 Prerequisites

Before running the project, prepare:

- Python 3.11 or another version supported by your dependencies
- pip
- MongoDB Atlas or a local MongoDB server
- Git
- A modern browser with webcam support
- A compatible YOLO model and its required dependencies
- A webcam for live detection

If the project uses a PyTorch-based model, check that the installed PyTorch version is compatible with your Python version and hardware.

---

## 📥 Installation

### Step 1: Clone the repository

```bash
git clone https://github.com/YOUR-USERNAME/CrimeSketch-ID.git
cd CrimeSketch-ID
```

Replace `YOUR-USERNAME` with your GitHub username.

### Step 2: Create a virtual environment

```bash
python -m venv venv
```

Activate it on Windows:

```bash
venv\Scripts\activate
```

### Step 3: Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If a `requirements.txt` file is not available, create one based on the packages actually used by your project. Avoid installing unused dependencies.

### Step 4: Configure environment variables

Create a `.env` file in the project root, next to `manage.py`:

```env
SECRET_KEY=replace-with-a-unique-secret-key
DEBUG=True

MONGODB_URI=mongodb://localhost:27017/
MONGODB_DATABASE=crimesketch_id
```

For MongoDB Atlas, replace the local URI with your Atlas connection string.


Replace the placeholders with your actual credentials and cluster details. If your password contains special characters, URL-encode them in the connection string.

**Security:** Never commit `.env` or publish database credentials in your GitHub repository. Keep `.env.example` free of real secrets.

### Step 5: Configure MongoDB

For MongoDB Atlas:

1. Create a cluster.
2. Create a database user.
3. Configure network access for your development machine.
4. Copy the Python connection string.
5. Add it to `.env`.
6. Verify the connection using the project's MongoDB connection code.

The application must use the MongoDB integration implemented in the repository. Do not assume that creating the database in Atlas automatically configures Django.

### Step 6: Configure the YOLO model

Place the compatible YOLO face-detection model in the path expected by the application.

For example, your project might use:

```text
models/
└── face_detection.pt
```

Update the model path in the relevant configuration if necessary.

Use a YOLO model trained for face detection. A general object-detection model may not detect faces as required.

Follow the model's license and document its source. Do not commit large model files to GitHub unless appropriate; consider providing download instructions instead.

### Step 7: Run the application

If the project requires no migrations, skip this step. Otherwise, follow the setup instructions in its README and run the applicable initialization commands.

```bash
python manage.py check
python manage.py runserver
```

Open:

```text
http://127.0.0.1:8000/
```

The default development server is intended for local testing, not production deployment.

---

## 📷 Webcam Requirements

- Grant camera permission when prompted by your browser.
- Use `http://127.0.0.1:8000/` for local development.
- For remote deployment, webcam access generally requires HTTPS.
- Close other applications that may be using the camera.
- Ensure the configured YOLO model and its dependencies are installed.
- Performance depends on image resolution, model size, CPU/GPU availability, and the number of detected faces.

---

## 🗂️ Suggested Project Structure

The exact structure may vary depending on your implementation.

```text
CrimeSketch-ID/
├── manage.py
├── config/
├── accounts/
├── dashboard/
├── candidates/
├── recognition/
├── searches/
├── analytics/
├── evaluation/
├── templates/
├── static/
│   ├── css/
│   ├── js/
│   └── images/
├── media/
├── models/
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## 🔐 Privacy and Security

- Use fictional, synthetic, consented, or appropriately licensed reference data for demonstrations.
- Restrict access to uploaded images and candidate records.
- Do not expose MongoDB credentials or Django secret keys.
- Validate image formats and file sizes.
- Apply authentication and authorization to protected pages.
- Obtain appropriate permission before capturing or processing people's faces.
- Define retention and deletion rules for images and search history.
- Do not use similarity rankings as the sole basis for decisions about individuals.

---

## ⚠️ Limitations

- Facial sketches can differ substantially from photographs.
- Detection accuracy depends on the YOLO model, image quality, lighting, and face size.
- Face detection is not the same as facial recognition.
- Similarity matching depends on the feature-extraction model and the quality of the reference database.
- A model trained on ordinary photographs may perform poorly on hand-drawn sketches.
- Multiple faces, occlusion, pose, and low-resolution frames may reduce performance.
- Results require appropriate validation; no accuracy figure should be claimed without a documented evaluation using a suitable dataset.

---

## 🧪 Testing

Run Django's system checks:

```bash
python manage.py check
```

Run the project's tests:

```bash
python manage.py test
```

The actual test coverage depends on the test suite implemented in the repository. Verify MongoDB connectivity, candidate management, image upload, YOLO detection, feature extraction, matching, and webcam behavior separately.

---

## 🔮 Future Enhancements

- Improved sketch-to-photo feature matching
- Better facial alignment and preprocessing
- Evaluation on appropriate benchmark datasets
- Performance optimization for multiple webcam faces
- More comprehensive search analytics
- Enhanced audit logging and privacy controls
- Improved accessibility and user experience

---

## 🎓 Project Purpose

CrimeSketch-ID is developed as an academic demonstration of web development, computer vision, object detection, feature comparison, database integration, and similarity-based search.

It is intended for educational and research use—not for establishing criminal identity, guilt, or legal conclusions.

---

## 👨‍💻 Author

**Harshal Nikumbh**

GitHub: https://github.com/HarshalNikumbh02

---


