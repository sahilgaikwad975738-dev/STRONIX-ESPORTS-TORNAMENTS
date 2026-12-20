# STRONIX-ESPORTS-TORNAMENTS
STRONIX ESPORTS is a Free Fire esports and tournament platform focused on competitive gaming, custom room matches, and exciting challenges. Our goal is to bring players together, promote esports talent, and create a professional gaming community.
# STRONIX ESPORTS – Free Fire Tournament Arena (Streamlit)

Google login, daily custom-room lobbies, UPI QR payment with UTR check, admin approval, coins wallet and leaderboard.

## Files
| File | Purpose |
|------|---------|
| `app.py` | the whole app |
| `requirements.txt` | Python packages |
| `.streamlit/config.toml` | dark orange theme |
| `.streamlit/secrets.toml.example` | template for Google login + admin password |
| `.gitignore` | keeps secrets and the database out of GitHub |

## Before you deploy
1. Open `app.py`, find `PASTE YOUR QR HERE` and paste your `QR_B64` text (or add a `paytm_qr.png` next to `app.py`).
2. In Google Cloud Console create an OAuth client (Web application) and add
   `https://YOUR-APP-NAME.streamlit.app/oauth2callback` as an authorized redirect URI.
3. Streamlit Cloud -> your app -> Settings -> Secrets: paste the content of `secrets.toml.example` with your real values.

## Run locally
```
pip install -r requirements.txt
streamlit run app.py
```

## Deploy on Streamlit Cloud
1. Push this folder to a GitHub repo.
2. share.streamlit.io -> New app -> choose the repo, branch `main`, main file `app.py`.
3. Add the Secrets (see above) and deploy.

## Notes
- `stronix.db` (SQLite) is created automatically. On Streamlit Cloud it is reset when the app restarts,
  so for real payments use a persistent host (VPS/Render with a disk) or an external database.
- Admin panel: Tournaments slide -> ADMIN PANEL (needs `ADMIN_PASSWORD`).
- Game rules: 2 coins per kill, 150 coins = 1 free match.
