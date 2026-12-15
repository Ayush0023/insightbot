# InsightBot: Windows laptop pe chalane ki guide

Ye guide step by step hai. Har step ke baad agla karo.

## 1. Zaroori software (ek baar install karna hai)

Job Hunter Agent ke liye ye pehle se install kar liye hain to ye step chhod do.

1. **Python 3.12**: python.org/downloads se download karo. Install karte waqt **"Add python.exe to PATH"** wala box zaroor tick karna.
2. **Node.js (LTS)**: nodejs.org se LTS version install karo.
3. **Git**: git-scm.com se install karo. Sab options default rehne do.

Check karne ke liye **PowerShell** kholo (Start menu mein "PowerShell" likho) aur ye chalao:

```powershell
python --version
node --version
git --version
```

Teeno ka version dikhe to sab theek hai.

## 2. Project folder laptop pe lao

Project ka folder (`insightbot`) apne laptop pe copy karo, jaise `C:\Projects\insightbot`.

## 3. Gemini API key (free)

Job Hunter Agent wali key yahan bhi chal jayegi. Nayi chahiye to:

1. [aistudio.google.com/apikey](https://aistudio.google.com/apikey) kholo, Google account se sign in karo.
2. **Create API key** dabao aur key copy karo.
3. Ye key **kisi ko mat bhejna**, chat mein bhi nahi, aur GitHub pe bhi nahi daalni. Ye sirf `.env` file mein rahegi.

## 4. Backend chalao

PowerShell mein:

```powershell
cd C:\Projects\insightbot\backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env
notepad .env
```

Notepad mein `GEMINI_API_KEY=` ke aage apni key paste karo, save karo, band karo.

> Agar `activate` pe "running scripts is disabled" error aaye, ek baar ye chalao, phir dobara activate karo:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

Ab key check karo:

```powershell
python scripts\check_llm.py
```

"Test OK" dikhe to key chal rahi hai. Error aaye to wahi message aur fix bata dega (galat key, region, quota, model). AI ke bina bhi chalana ho to `.env` mein `LLM_PROVIDER=offline` kar do; tab simple sawaalon ka jawab rules se aayega.

Server start karo:

```powershell
uvicorn app.main:app --reload
```

Ye window khuli rehne do. Browser mein `http://localhost:8000/docs` khologe to API dikhega.

## 5. Frontend chalao

**Nayi** PowerShell window kholo:

```powershell
cd C:\Projects\insightbot\frontend
npm install
npm run dev
```

Browser mein `http://localhost:5173` kholo. Teen sample files mein se koi ek dabao (Electronics shop sales, Class 10 marks, Company HR), ya apni Excel/CSV file daalo, aur sawaal poochho.

Upar right mein green dot ke saath AI ka naam dikhe (jaise "Gemini · ...") to asli AI chal raha hai.

Roz chalane ke liye sirf ye do kaam: backend folder mein `.venv\Scripts\activate` aur `uvicorn app.main:app --reload`, aur frontend folder mein `npm run dev`.

## 6. Tests chalao (interview mein dikhane ke liye accha hai)

```powershell
cd C:\Projects\insightbot\backend
.venv\Scripts\activate
pytest
python -m eval.run_eval
python -m eval.run_eval --ai

cd ..\frontend
npm test
```

`--ai` wala run aapki Gemini key se 20 sawaal poochhta hai aur batata hai kitne sahi aaye. Ye number README mein likh sakte ho. Free key ki limit hoti hai, to ise baar baar mat chalana.

## 7. GitHub pe push karo

1. github.com pe **New repository** banao, naam `insightbot`. README add mat karna, khali repo banao.
2. PowerShell mein project folder pe jao:

```powershell
cd C:\Projects\insightbot
git init
git add .
git status
```

3. `git status` ki list dhyan se dekho: **`.env` list mein nahi hona chahiye.** `.gitignore` usse rokta hai. Agar `.env` dikhe to ruk jao, aage mat badho.
4. Phir:

```powershell
git commit -m "InsightBot: AI data analyst with FastAPI, LangGraph, DuckDB, React"
git branch -M main
git remote add origin https://github.com/APNA-USERNAME/insightbot.git
git push -u origin main
```

`APNA-USERNAME` ki jagah apna GitHub username likho. Pehli baar push pe browser mein GitHub login maangega.

Push ke baad GitHub pe **Actions** tab mein tests apne aap chalenge (green tick matlab sab pass).

## 8. Screenshots daalo

App chala ke 4 screenshots lo (notebook mein ek jawab, "Fixed 1 error" wala cell, Dashboard, dark mode), `docs\screenshots\` mein save karo, aur `README.md` ke Screenshots section mein comment marks hata do.

## 9. Deploy (jab karna ho)

README ke "Deploy for free" section mein steps hain: Render ya Hugging Face Spaces. Wahan bhi key sirf us site ke **Environment variables / Secrets** mein daalni hai, code mein nahi.

## Common problems

| Problem | Fix |
|---|---|
| `python` command nahi mila | Python dobara install karo, "Add to PATH" tick karke |
| Frontend pe "Cannot reach the server" | Backend wali window band to nahi? `uvicorn` chal raha hona chahiye |
| Upar "AI key problem" dikhe | Settings (gear icon) mein **Test connection** dabao; wahan reason aur fix likha aayega. `.env` theek karke backend restart karo |
| Excel upload pe error | File .xlsx honi chahiye (purani .xls nahi), aur 20 MB se chhoti. Excel mein "Save As" → .xlsx kar lo |
| Jawab galat lage | Cell mein SQL dekho, "Edit as SQL" se khud theek karke chala sakte ho, ya sawaal mein column ka naam daal ke poochho |
| Port 8000 busy | Purana backend band karo, ya `uvicorn app.main:app --reload --port 8001` aur `frontend\vite.config.js` mein 8000 ko 8001 karo |
