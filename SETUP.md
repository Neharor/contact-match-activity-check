# Setup: Contact Match & Activity Check

## 1. Install VS Code

Download from https://code.visualstudio.com/ and install. Open it, go to **Extensions** and install **Python**.

## 2. Install Python

Download Python 3.10 or newer from https://www.python.org/downloads/ and install.
On Windows, tick **Add Python to PATH**.

## 3. Get the project

Download the code from https://github.com/Neharor/contact-match-activity-check (**Code > Download ZIP**, then unzip), or run:

```
git clone https://github.com/Neharor/contact-match-activity-check.git
```

In VS Code, choose **File > Open Folder** and select the project folder.

## 4. Run the project

Open **Terminal > New Terminal** in VS Code and run:

Mac:

```
cd contact-match-activity-check
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Windows:

```
cd contact-match-activity-check
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens in your browser at http://localhost:8501. Press `Ctrl + C` in the terminal to stop it.

Next time, activate the venv and run only `streamlit run app.py`.

## 5. Use it

Start at **Step 1**, pick the sample file, select columns, write the rules in plain words, click **Save the rules**, then **Run**. Click **Next** to move through Steps 2 to 6.

## Troubleshooting

- `streamlit: command not found`: activate the venv again.
- `No module named ...`: run `pip install -r requirements.txt` again.
- Port busy: `streamlit run app.py --server.port 8502`.
- Pages open but show nothing or an error (Windows): update Streamlit with `pip install -U -r requirements.txt` and use Python 3.10 or newer. Read the red text in the terminal, it names the problem.
- Where the rules sheet lives: in your OneDrive or Google Drive folder if there is one, else in your Documents folder (`Contact Matching Rules`). To pick another folder, set `RULES_DIR` before running (Windows: `set RULES_DIR=C:\path\to\folder`).
