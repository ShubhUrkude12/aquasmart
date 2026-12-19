# AquaSmart – AI Irrigation (PS 1.1, El Niño Hackathon)
Run: `pip install -r requirements.txt` then `python app.py` and open http://localhost:5000

- `app.py` – Flask backend: demo fields, water-balance engine, API, fake sensor clock (1 tick ≈ 4 s ≈ 1 day)
- `static/index.html` – dashboard (polls the API every 4 s)

API: GET /api/fields, /api/fields/<id>, /api/summary, /api/log · POST /api/scenario, /api/irrigate, /api/auto, /api/sensor
Real sensor later: ESP32 sends POST /api/sensor {"field_id":0,"moisture":23.4}
All data is demo data. Edit FIELDS / CROPS / SCEN at the top of app.py.
