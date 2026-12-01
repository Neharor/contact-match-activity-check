# How to run "Contact Match & Activity Check"

## 1. Install (one time)
1. **Python 3.10 or newer**: download from https://www.python.org/downloads/ and install.
   On Windows, tick **"Add Python to PATH"** on the first screen.
2. **Visual Studio Code**: download from https://code.visualstudio.com/ and install.
3. In VS Code, open **Extensions** (left bar) and install **Python** (by Microsoft).

## 2. Open the project
1. VS Code: **File > Open Folder**, then choose the `frontend` folder.
2. Open the terminal: **Terminal > New Terminal**.

## 3. Set up (one time)
Run these in the terminal.

Mac / Linux:
```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Windows:
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## 4. Run
```
streamlit run app.py
```
The app opens in your browser at http://localhost:8501. To stop it, press `Ctrl + C` in the terminal.

Next time, only activate the venv (the `source` or `activate` line) and run step 4.

## 5. Use it
1. **Step 1**: pick the sample file or upload yours, select columns, write the rules in plain words, click **Save the rules**, then **Run**.
2. Click **Next** to go through Steps 2 to 6.

## 6. One-time rules sheet (optional)
The rules sheet is stored in a synced Google Drive or OneDrive folder (`Contact Matching Rules`). Install Google Drive for desktop or OneDrive and sign in, so the sheet can sync.

## Troubleshooting
- `streamlit: command not found`: the venv is not active. Run the `activate` line again.
- `No module named ...`: run `pip install -r requirements.txt` again.
- Port busy: run `streamlit run app.py --server.port 8502`.
