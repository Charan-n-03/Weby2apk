<div align="center">
  <img src="static/images/logo.svg" alt="Weby2APK Logo" width="150" height="150" />
  <h1>✨ Weby2APK ✨</h1>
  <p><strong>Convert any Website into a Native Android App in Seconds.</strong></p>
  <p><strong style="color: red;">(Note: This is a AI Generated Project 😅)</strong></p>
</div>

<br>

## 🌟 About Weby2APK

Weby2APK is a powerful, self-hosted web application that instantly transforms any website URL into a fully functional, compiled Android `.apk` file. Say goodbye to complex Android Studio setups, tangled Gradle configurations, and Java exceptions. 

Simply enter your website URL, upload a custom icon if you'd like, and the Weby2APK engine will spin up a native Android project using a modern WebView container. It automatically compiles it silently on the backend and hands you a downloadable, install-ready APK file.

### ✨ Features
- **🚀 One-Click Generation**: No coding required. Server-side Gradle compilation.
- **🎨 Custom App Icons**: Upload any PNG or JPG to represent your app on the home screen.
- **🔄 Auto-Rotation Enabled**: Fluidly adapts between portrait and landscape modes.
- **🔔 Push Notifications Built-in**: The Android wrapper auto-grants Web Notification permissions to your site out-of-the-box.
- **💧 Premium UI Design**: Powered by a beautiful responsive glassmorphism dark mode with interactive elements.
- **🔒 Local Accounts**: Secure email/phone and password authentication using encrypted session cookies.

---

## 🛠️ Tech Stack & Languages

- **Frontend**: HTML5, Vanilla CSS3 (Custom Glass UI & Animations), vanilla JavaScript
- **Backend API Engine**: Python 3.10+, Flask Framework
- **Authentication**: Flask-Login, Bcrypt Password Hashing
- **Database**: MySQL (via SQLAlchemy ORM & PyMySQL)
- **APK Compilation Engine**: Java 23, Android SDK tools, Gradle Wrappers `gradelw`
- **Web Scraping Toolkit**: BeautifulSoup4, lxml, Requests

---

## ⚙️ Requirements & Prerequisites

To run this application locally, you will need the following installed on your machine:

1. **Python 3.10 or higher**: [Download Python here](https://www.python.org/downloads/)
2. **Java Development Kit (JDK) 23**: Required by the Gradle build system. [Download JDK 23 here](https://jdk.java.net/23/)
3. **Android SDK / Command line tools**: Required for compiling Android apps.
4. **MySQL Database Server**: [Download MySQL Community Server](https://dev.mysql.com/downloads/mysql/) or use [XAMPP](https://www.apachefriends.org/index.html) to run a local SQL server.

---

## 🚀 Step-by-Step Installation Guide 

This guide assumes you are using **Windows**. Follow these steps strictly, one by one.

### Step 1: Clone or Download the Project
Extract this `weby2apk` folder to your computer (e.g., your Desktop).
Open a terminal (Command Prompt or PowerShell) inside this folder. To do this quickly, open the folder, click on the address bar at the top of the window, type `cmd`, and hit **Enter**.

### Step 2: Create a Virtual Environment

It is best to isolate Python files so they don't conflict with other apps on your computer. Run:
```bash
python -m venv venv
```
Activate the environment:
```bash
venv\Scripts\activate
```
*(You should see `(venv)` appear next to your command prompt cursor).*

### Step 3: Install Required Dependencies
With the virtual environment active, install all the Python libraries the engine needs:
```bash
pip install -r requirements.txt
```

### Step 4: Configure the Environment Variables
1. Make a copy of the `.env.example` file and rename it to exactly `.env`.
2. Open the `.env` file in Notepad.
3. Replace the placeholder for `ANDROID_SDK_PATH` with the real path to your Android SDK. 
   - *Example*: `C:/Users/YourName/AppData/Local/Android/Sdk`
4. Set the `DATABASE_URL` to point to a MySQL database.
   - *Example*: `mysql+pymysql://root:password@localhost:3306/weby2apk`
   - *(Make sure you create a database named `weby2apk` in your MySQL server first)*.

### Step 5: Initialize the Database
Open your MySQL shell and create a brand new database:
```sql
CREATE DATABASE weby2apk;
```

Now, open your terminal (with your virtual environment still active), and let the application build all your tables automatically:
```bash
python -c "from app import create_app, db; app = create_app(); app.app_context().push(); db.create_all()"
```
```bash
flask init-db
```

### Step 6: Start the Weby2APK Local Server!
Run the app!
```bash
flask run
```
You should see output telling you the server is running on `http://127.0.0.1:5000`. 
Open your web browser and navigate to that link. **You are ready to compile APKs!** 🎉

---

## 🛑 Troubleshooting

**Gradle Errors / ClassNotFoundException:**
Double-check that you installed **Java JDK (not just JRE)** and that your Java environment variables (`JAVA_HOME`) are pointing to the correct JDK 23 folder.

**SDK Path Not Found:**
Ensure your `.env` file lists the `ANDROID_SDK_PATH` with forward slashes (`/`), e.g., `C:/Users/CHARAN/AppData/Local/Android/Sdk`.

**APK Installation problem:**
If .apk file is not installing on your device by inbuilt installer , Then try installing it through APKMirror app(Available in playstore).
<br>
<p align="center"><i>Made with ❤️ by Weby2APK.</i></p>
